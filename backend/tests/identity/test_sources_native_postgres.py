"""HTTP + actual Windows read-only metadata handles + a fresh synthetic TLS database."""

import builtins
from pathlib import Path
from uuid import uuid4

from backend.tests import test_source_storage
from fastapi.testclient import TestClient
from pydantic import SecretStr

from document_platform.infrastructure.persistence.database import connect_database
from document_platform.ingestion_runtime import build_ingestion_service
from document_platform.main import create_app

from .conftest import TEST_PASSWORD
from .test_api_postgres import ORIGIN, headers, sign_in

readonly_origin = test_source_storage.readonly_origin


def test_native_source_http_preview_never_reads_content_or_creates_work(
    pg_environment, readonly_origin, monkeypatch
):
    settings, identity, admin = pg_environment
    storage, source_path, _ = readonly_origin
    settings = settings.model_copy(
        update={
            "ai_enabled": True,
            "ai_api_key": SecretStr("synthetic-no-provider-call"),
            "source_step_entries": 1,
        }
    )
    login = identity.login(admin.username, TEST_PASSWORD)
    ingestion = build_ingestion_service(settings, identity)
    fonds = ingestion.create_fonds(
        login.token, login.csrf_token, "Native synthetic fonds", "N" + uuid4().hex[:10].upper()
    )
    app = create_app(settings, identity=identity)
    app.state.source_service.storage = storage
    original_open = builtins.open
    original_path_open = Path.open

    def guarded_open(file, *args, **kwargs):
        if str(file).casefold().endswith(".pdf"):
            raise AssertionError("F010B must not read PDF content")
        return original_open(file, *args, **kwargs)

    def guarded_path_open(path, *args, **kwargs):
        if path.suffix.casefold() == ".pdf":
            raise AssertionError("F010B must not read PDF content")
        return original_path_open(path, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", guarded_open)
    monkeypatch.setattr(Path, "open", guarded_path_open)

    def work_counts():
        with connect_database(settings) as db:
            return tuple(
                db.execute("SELECT count(*) AS n FROM " + table).fetchone()["n"]
                for table in (
                    "ingestion.documents",
                    "ingestion.jobs",
                    "ingestion.outbox",
                    "processing.executions",
                    "processing.provider_calls",
                )
            )

    before = work_counts()
    with TestClient(app, base_url=ORIGIN) as client:
        assert sign_in(client, admin.username, TEST_PASSWORD).status_code == 200

        def post(path, body):
            response = client.post("/api/v1/ingestion/" + path, json=body, headers=headers(client))
            assert response.status_code in {200, 201}, response.json()
            return response.json()

        source = post(
            "sources",
            {
                "label": "Native synthetic source",
                "binding_ref": "fixture",
                "reason": "Synthetic read-only source",
            },
        )
        scope = post(
            f"fonds/{fonds['id']}/source-scopes",
            {
                "source_id": source["id"],
                "label": "Virtual UFM root",
                "prefix_components": ["UFM"],
                "reason": "Synthetic scoped source",
            },
        )
        directory = post(
            f"source-scopes/{scope['id']}/directories/list", {"path_components": [], "limit": 1}
        )
        while directory["next_cursor"] and not directory["directories"]:
            directory = post(
                f"source-scopes/{scope['id']}/directories/list",
                {"path_components": [], "limit": 1, "cursor": directory["next_cursor"]},
            )
        assert directory["directories"][0]["path_components"] == ["Correspondencia"]
        preview = post("source-previews", {"scope_id": scope["id"], "path_components": []})
        while preview["next_cursor"]:
            preview = post(
                f"source-previews/{preview['id']}/continue", {"cursor": preview["next_cursor"]}
            )
        assert preview["state"] == "finished" and preview["coverage"] == "complete"
        assert preview["regular_pdf_candidates"] == 2
        assert preview["potential_duplicate_codes"] is None
        assert preview["content_hashes_checked"] is False
        assert preview["pdf_structure_checked"] is False
        page = post(f"source-previews/{preview['id']}/entries/list", {})
        assert {row["name"] for row in page["entries"]} == {"CAB001.PDF", "CAB002.pdf"}
        assert all(row["potential_duplicate"] is None for row in page["entries"])
        assert "private.pdf" not in str(page) and str(source_path) not in str(page)
    assert work_counts() == before
    assert not app.state.source_service.executions
