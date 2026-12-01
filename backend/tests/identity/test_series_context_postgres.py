"""F010A with isolated synthetic PostgreSQL databases, verified TLS and no AI/broker."""

import os
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.types.json import Jsonb

from document_platform.domain.identity.models import ConflictError, PermissionDenied
from document_platform.infrastructure.persistence.database import connect_database
from document_platform.infrastructure.persistence.ingestion import IngestionRepository
from document_platform.ingestion_runtime import build_ingestion_service
from document_platform.main import create_app

from .conftest import TEST_PASSWORD, new_environment

REASON = "Asignación administrativa sintética"


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    if os.environ.get("RUN_PG_INTEGRATION") != "1":
        pytest.skip("Set RUN_PG_INTEGRATION=1 for isolated synthetic PostgreSQL F010A checks")
    settings, identity, admin = new_environment()
    settings = settings.model_copy(update={"storage_root": tmp_path_factory.mktemp("f010a")})
    service = build_ingestion_service(settings, identity)
    login = identity.login(admin.username, TEST_PASSWORD)
    return SimpleNamespace(settings=settings, identity=identity, service=service, login=login)


@pytest.fixture
def env(base):
    suffix = uuid4().hex[:10].upper()
    fonds = base.service.create_fonds(
        base.login.token, base.login.csrf_token, "Fondo sintético A", "A" + suffix
    )
    other = base.service.create_fonds(
        base.login.token, base.login.csrf_token, "Fondo sintético B", "B" + suffix
    )
    batch, item, document = uuid4(), uuid4(), uuid4()
    with connect_database(base.settings) as connection:
        connection.execute(
            "INSERT INTO ingestion.batches(id,fonds_id,actor_id,state) "
            "VALUES(%s,%s,%s,'completed')",
            (batch, fonds["id"], base.identity.me(base.login.token).id),
        )
        connection.execute(
            """INSERT INTO ingestion.intake_items(id,batch_id,original_name,fingerprint,state)
            VALUES(%s,%s,%s,%s,'admitted')""",
            (item, batch, "CAB0001.pdf", Jsonb({"synthetic": True})),
        )
        connection.execute(
            """INSERT INTO ingestion.documents(
            id,fonds_id,item_id,code,sha256,size_bytes,pages,relative_path)
            VALUES(%s,%s,%s,%s,%s,42,1,%s)""",
            (
                document,
                fonds["id"],
                item,
                "CAB0001_" + suffix,
                "a" * 64,
                f"{fonds['storage_key']}/processing/{item}.pdf",
            ),
        )
    return SimpleNamespace(**base.__dict__, fonds=fonds, other=other, document=document)


def values(series_id=None, **changes):
    return {
        "series_id": series_id,
        "box_number": "003",
        "folder_number": "001",
        "folder_name": "Carpeta sintética",
        "document_number": None,
        **changes,
    }


def series(env, fonds=None):
    return env.service.create_series(
        env.login.token,
        env.login.csrf_token,
        (fonds or env.fonds)["id"],
        "Correspondencia sintética",
        REASON,
    )


def update(env, revision, fields):
    return env.service.update_context(
        env.login.token,
        env.login.csrf_token,
        env.document,
        revision,
        fields,
        REASON,
    )


def test_history_preserves_identity_and_has_no_processing_side_effect(env):
    with connect_database(env.settings) as connection:
        before = connection.execute(
            "SELECT * FROM ingestion.documents WHERE id=%s", (env.document,)
        ).fetchone()
        job_count = connection.execute("SELECT count(*) AS n FROM ingestion.jobs").fetchone()["n"]
    initial = env.service.context(env.login.token, env.document)
    assert initial["revision"] == 0 and initial["series_id"] is None
    assert env.service.context_revisions(env.login.token, env.document) == []
    selected = series(env)
    with connect_database(env.settings) as connection:
        created_audit = connection.execute(
            """SELECT action,fonds_id FROM identity.audit_logs
            WHERE resource_id=%s AND action='series.create' AND outcome='ok'""",
            (selected["id"],),
        ).fetchall()
        assert created_audit == [{"action": "series.create", "fonds_id": env.fonds["id"]}]
    first = update(env, 0, values(selected["id"]))
    second = update(env, 1, values(selected["id"], box_number="0007-B"))
    assert first["revision"] == 1 and first["series_revision"] == 1
    assert second["box_number"] == "0007-B" and second["revision"] == 2
    history = env.service.context_revisions(env.login.token, env.document)
    assert [r["box_number"] for r in history] == ["0007-B", "003"]
    assert all(r["actor_id"] is not None and r["reason"] == REASON for r in history)
    with connect_database(env.settings) as connection:
        assert (
            connection.execute(
                "SELECT * FROM ingestion.documents WHERE id=%s", (env.document,)
            ).fetchone()
            == before
        )
        assert (
            connection.execute("SELECT count(*) AS n FROM ingestion.jobs").fetchone()["n"]
            == job_count
        )
        actions = connection.execute(
            """SELECT action FROM identity.audit_logs
            WHERE resource_id=%s AND fonds_id=%s AND outcome='ok'""",
            (env.document, env.fonds["id"]),
        ).fetchall()
        assert any(r["action"] == "documents.context.update" for r in actions)


def test_deactivated_series_preserves_history_and_allows_clear(env):
    selected = series(env)
    update(env, 0, values(selected["id"]))
    renamed = env.service.revise_series(
        env.login.token,
        env.login.csrf_token,
        selected["id"],
        1,
        "Etiqueta corregida sintética",
        False,
        REASON,
    )
    assert renamed["revision"] == 2 and not renamed["active"]
    current = env.service.context(env.login.token, env.document)
    assert current["series_name"] == selected["name"]
    assert current["series_current_name"] == renamed["name"]
    assert current["series_active"] is False
    kept = update(env, 1, values(selected["id"], folder_number="0002"))
    assert kept["series_revision"] == 2
    update(env, 2, values())
    with pytest.raises(ConflictError):
        update(env, 3, values(selected["id"]))
    assert env.service.context(env.login.token, env.document)["revision"] == 3
    assert len(env.service.series_revisions(env.login.token, selected["id"])) == 2
    with pytest.raises(ConflictError):
        env.service.revise_series(
            env.login.token,
            env.login.csrf_token,
            selected["id"],
            1,
            "Revisión obsoleta",
            True,
            REASON,
        )


def test_cross_fonds_series_is_rejected_by_service_and_database(env):
    foreign = series(env, env.other)
    with pytest.raises(PermissionDenied):
        update(env, 0, values(foreign["id"]))
    with (
        connect_database(env.settings) as connection,
        pytest.raises(psycopg.errors.ForeignKeyViolation),
        connection.transaction(),
    ):
        connection.execute(
            """INSERT INTO ingestion.document_context_revisions(
            document_id,fonds_id,revision,series_id,series_revision,actor_id,reason)
            VALUES(%s,%s,1,%s,1,%s,%s)""",
            (
                env.document,
                env.fonds["id"],
                foreign["id"],
                env.identity.me(env.login.token).id,
                REASON,
            ),
        )
    assert env.service.context(env.login.token, env.document)["revision"] == 0


def test_ordinary_reader_cannot_mutate_even_with_permission_strings(env):
    user = env.identity.create_user(
        env.login.token,
        env.login.csrf_token,
        "reader_" + uuid4().hex[:10],
        TEST_PASSWORD,
    )
    env.identity.set_permissions(
        env.login.token,
        env.login.csrf_token,
        user.id,
        frozenset({"documents.read"}),
        REASON,
    )
    env.service.grant(
        env.login.token,
        env.login.csrf_token,
        env.fonds["id"],
        user.id,
        True,
        REASON,
    )
    with connect_database(env.settings) as connection:
        for permission in ("series.manage", "documents.context.update"):
            connection.execute(
                "INSERT INTO identity.user_permissions(user_id,permission_code) VALUES(%s,%s)",
                (user.id, permission),
            )
    login = env.identity.login(user.username, TEST_PASSWORD)
    selected = series(env)
    assert env.service.series(login.token, env.fonds["id"])
    assert env.service.context(login.token, env.document)["revision"] == 0
    for operation in [
        lambda: env.service.create_series(
            login.token,
            login.csrf_token,
            env.fonds["id"],
            "Prohibida",
            REASON,
        ),
        lambda: env.service.revise_series(
            login.token,
            login.csrf_token,
            selected["id"],
            1,
            "Prohibida",
            False,
            REASON,
        ),
        lambda: env.service.update_context(
            login.token,
            login.csrf_token,
            env.document,
            0,
            values(),
            REASON,
        ),
        lambda: env.service.series(login.token, env.other["id"]),
    ]:
        with pytest.raises(PermissionDenied):
            operation()
    env.service.grant(
        env.login.token,
        env.login.csrf_token,
        env.fonds["id"],
        user.id,
        False,
        REASON,
    )
    with pytest.raises(PermissionDenied):
        env.service.context(login.token, env.document)


def test_competing_context_commands_do_not_overwrite(env):
    def run(number):
        try:
            return update(env, 0, values(box_number=number))["revision"]
        except ConflictError:
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as executor:
        outcomes = list(executor.map(run, ["0003", "0004"]))
    assert sorted(str(x) for x in outcomes) == ["1", "conflict"]
    assert len(env.service.context_revisions(env.login.token, env.document)) == 1


def test_audit_failure_rolls_back_snapshot(env, monkeypatch):
    def fail(*args):
        raise RuntimeError("synthetic audit failure")

    with monkeypatch.context() as patch:
        patch.setattr(IngestionRepository, "audit", fail)
        with pytest.raises(RuntimeError, match="synthetic audit"):
            update(env, 0, values())
    assert env.service.context(env.login.token, env.document)["revision"] == 0


def test_http_snapshot_csrf_and_conflict_contract(env):
    origin = "https://localhost:8443"
    with TestClient(create_app(env.settings, identity=env.identity), base_url=origin) as client:
        root = "/api/v1/ingestion"
        url = root + f"/documents/{env.document}/context"
        assert client.get(url).status_code == 401
        csrf = client.get("/api/v1/auth/csrf").json()["csrf_token"]
        assert (
            client.post(
                "/api/v1/auth/login",
                json={"username": "test_admin", "password": TEST_PASSWORD},
                headers={"Origin": origin, "X-CSRF-Token": csrf},
            ).status_code
            == 200
        )
        csrf = client.get("/api/v1/auth/csrf").json()["csrf_token"]
        headers = {"Origin": origin, "X-CSRF-Token": csrf}
        body = {"expected_revision": 0, **values(), "reason": REASON}
        assert client.put(url, json=body).status_code == 403
        assert (
            client.put(
                url,
                json=body | {"code": "REPLACE"},
                headers=headers,
            ).status_code
            == 422
        )
        assert (
            client.put(
                url,
                json=body | {"expected_revision": True},
                headers=headers,
            ).status_code
            == 422
        )
        assert (
            client.put(
                url,
                json={k: v for k, v in body.items() if k != "folder_name"},
                headers=headers,
            ).status_code
            == 422
        )
        response = client.put(url, json=body, headers=headers)
        assert response.status_code == 200 and response.json()["revision"] == 1
        assert response.headers["Cache-Control"] == "no-store"
        assert client.put(url, json=body, headers=headers).status_code == 409
        assert len(client.get(url + "/revisions").json()) == 1
