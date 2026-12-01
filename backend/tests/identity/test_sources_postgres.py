"""F010B integration uses new synthetic databases, metadata streams and no document content."""

import os
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from document_platform.application.sources.service import SourceService, encoded
from document_platform.domain.identity.models import ConflictError, IdentityError, PermissionDenied
from document_platform.domain.sources.models import Binding, SourceFault
from document_platform.infrastructure.persistence.database import connect_database
from document_platform.infrastructure.persistence.sources import SourceUnitOfWork
from document_platform.ingestion_runtime import build_ingestion_service
from document_platform.main import create_app

from .conftest import TEST_PASSWORD, new_environment

REASON = "Synthetic administration reason"


class FakeStorage:
    def __init__(self):
        self.value = Binding("fixture", 1, "a" * 64, Path("X:/synthetic-read-only"), 1, 1)
        self.records = []
        self.probes = 0
        self.yielded = 0
        self.closed = 0
        self.unavailable = False
        self.config_changed = False
        self.on_yield = None

    def configured(self, ref):
        assert ref == self.value.ref
        return replace(self.value, fingerprint="b" * 64) if self.config_changed else self.value

    def bindings(self):
        return [{"binding_ref": self.value.ref, "revision": self.value.revision}]

    def binding(self, ref):
        value = self.configured(ref)
        self.validate(value)
        return value

    def validate(self, binding):
        self.probes += 1
        if self.unavailable:
            raise SourceFault("source_unavailable")

    def walk(self, binding, scope, selected, recursive):
        self.probes += 1
        try:
            for entry in self.records:
                self.yielded += 1
                if self.on_yield:
                    self.on_yield()
                yield dict(entry)
        finally:
            self.closed += 1


def pdf(index=0, name=None):
    name = name or f"DOC{index:07}.pdf"
    return dict(
        path_components=[name], name=name, kind="pdf", size_bytes=42, mtime_ns=1, reason=None
    )


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    if os.environ.get("RUN_PG_INTEGRATION") != "1":
        pytest.skip("Opt in to synthetic PostgreSQL integration")
    settings, identity, admin = new_environment()
    settings = settings.model_copy(
        update={"storage_root": tmp_path_factory.mktemp("source-runtime")}
    )
    login = identity.login(admin.username, TEST_PASSWORD)
    ingestion = build_ingestion_service(settings, identity)
    return SimpleNamespace(settings=settings, identity=identity, login=login, ingestion=ingestion)


@pytest.fixture
def env(base):
    fonds = base.ingestion.create_fonds(
        base.login.token, base.login.csrf_token, "Synthetic fonds", "S" + uuid4().hex[:10].upper()
    )
    storage = FakeStorage()
    settings = base.settings.model_copy(
        update={"source_step_entries": 1000, "source_step_seconds": 2}
    )
    service = SourceService(SourceUnitOfWork(settings), base.identity, storage, settings)
    source = service.create_source(
        base.login.token, base.login.csrf_token, "Synthetic source", "fixture", REASON
    )
    scope = service.create_scope(
        base.login.token,
        base.login.csrf_token,
        fonds["id"],
        source["id"],
        "Synthetic scope",
        [fonds["storage_key"]],
        "filename_v1",
        REASON,
    )
    value = SimpleNamespace(
        **(base.__dict__ | {"settings": settings}),
        service=service,
        storage=storage,
        source=source,
        scope=scope,
        fonds=fonds,
    )
    yield value
    service.close()


def start(env):
    return env.service.create_preview(env.login.token, env.login.csrf_token, env.scope["id"], [])


def step(env, row):
    return env.service.continue_preview(
        env.login.token, env.login.csrf_token, row["id"], row["next_cursor"]
    )


def test_stream_over_5000_entries_is_incremental_and_last_step_idempotent(env):
    env.storage.records = [pdf(i) for i in range(5007)]
    with connect_database(env.settings) as connection:
        jobs = connection.execute("SELECT count(*) AS n FROM ingestion.jobs").fetchone()["n"]
    row = start(env)
    first = step(env, row)
    assert first["pdf_named_entries"] == 1000 and first["state"] == "paused"
    assert env.storage.yielded == 1000
    assert step(env, row) == first
    with pytest.raises(ConflictError):
        start(env)
    previous = row
    while first["next_cursor"]:
        previous, first = first, step(env, first)
    assert first["state"] == "finished" and first["coverage"] == "complete"
    assert first["regular_pdf_candidates"] == 5007 and first["known_size_bytes"] == 5007 * 42
    assert step(env, previous) == first
    page = env.service.entries(env.login.token, env.login.csrf_token, row["id"], limit=100)
    assert len(page["entries"]) == 100 and page["next_cursor"]
    with connect_database(env.settings) as connection:
        assert (
            connection.execute("SELECT count(*) AS n FROM ingestion.jobs").fetchone()["n"] == jobs
        )
        stored = connection.execute(
            "SELECT * FROM ingestion.source_previews WHERE id=%s", (row["id"],)
        ).fetchone()
        payloads = connection.execute(
            "SELECT payload,metadata_bytes FROM ingestion.source_observations WHERE preview_id=%s",
            (row["id"],),
        ).fetchall()
        assert all(p["metadata_bytes"] == encoded(p["payload"]) for p in payloads)
        assert stored["metadata_bytes"] == stored["selection_bytes"] + encoded(
            stored["counters"]
        ) + sum(p["metadata_bytes"] for p in payloads)
    assert env.storage.closed >= 2


def test_owner_csrf_config_and_disconnected_observations(env):
    env.storage.records = [pdf()]
    row = start(env)
    initial = env.storage.probes
    other = env.identity.create_user(
        env.login.token,
        env.login.csrf_token,
        "other_" + uuid4().hex[:10],
        TEST_PASSWORD,
        is_superuser=True,
    )
    other_login = env.identity.login(other.username, TEST_PASSWORD)
    with pytest.raises(PermissionDenied):
        env.service.preview(other_login.token, row["id"])
    assert row["id"] in env.service.executions
    assert env.storage.probes == initial
    with pytest.raises(IdentityError):
        env.service.continue_preview(env.login.token, "invalid", row["id"], row["next_cursor"])
    # Invalid CSRF may close this session's own traversal; recover with a fresh preview.
    row = start(env)
    row = step(env, row)
    env.storage.unavailable = True
    assert env.service.preview(env.login.token, row["id"])["state"] == "finished"
    assert (
        len(env.service.entries(env.login.token, env.login.csrf_token, row["id"])["entries"]) == 1
    )
    env.storage.config_changed = True
    with pytest.raises(PermissionDenied):
        env.service.entries(env.login.token, env.login.csrf_token, row["id"])


def test_cursor_expiry_restart_cancellation_and_result_ttl(env):
    now = [datetime.now(UTC)]
    env.service.clock = lambda: now[0]
    env.storage.records = [pdf(i) for i in range(1002)]
    row = step(env, start(env))
    now[0] += timedelta(seconds=901)
    expired = env.service.preview(env.login.token, row["id"])
    assert expired["state"] == "interrupted" and expired["stop_reason"] == "cursor_expired"
    assert (
        len(env.service.entries(env.login.token, env.login.csrf_token, row["id"])["entries"]) == 20
    )
    new = start(env)
    env.service.close()
    replacement = SourceService(
        SourceUnitOfWork(env.settings), env.identity, env.storage, env.settings, lambda: now[0]
    )
    try:
        assert replacement.preview(env.login.token, new["id"])["state"] == "interrupted"
        fresh = replacement.create_preview(
            env.login.token, env.login.csrf_token, env.scope["id"], []
        )
        cancelled = replacement.cancel_preview(env.login.token, env.login.csrf_token, fresh["id"])
        assert cancelled["state"] == "cancelled"
        now[0] += timedelta(days=1)
        with pytest.raises(PermissionDenied):
            replacement.preview(env.login.token, row["id"])
    finally:
        replacement.close()


def test_quota_counts_retained_expired_results_and_marks_partial(env):
    env.service.settings = env.settings.model_copy(update={"source_preview_bytes": 1800})
    env.storage.records = [pdf(i) for i in range(100)]
    row = step(env, start(env))
    assert row["state"] == "interrupted" and row["stop_reason"] == "metadata_quota"
    assert row["coverage"] == "partial" and row["regular_pdf_candidates"] < 100
    with connect_database(env.settings) as connection:
        total = connection.execute(
            "SELECT sum(metadata_bytes) AS n FROM ingestion.source_previews"
        ).fetchone()["n"]
    env.service.settings = env.settings.model_copy(update={"source_total_bytes": int(total) + 50})
    env.service.clock = lambda: datetime.now(UTC) + timedelta(days=2)
    with pytest.raises(ConflictError):
        start(env)


def test_http_extra_fields_csrf_and_ordinary_permission_do_not_probe_origin(env):
    app = create_app(env.settings, identity=env.identity)
    app.state.source_service.close()
    # Router closures use the composed instance; replace its storage with a metadata spy.
    app.state.source_service.storage = env.storage
    client = TestClient(app, base_url="https://localhost:8443")
    csrf = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    login = client.post(
        "/api/v1/auth/login",
        json={"username": "test_admin", "password": TEST_PASSWORD},
        headers={"Origin": "https://localhost:8443", "X-CSRF-Token": csrf},
    )
    assert login.status_code == 200
    initial = env.storage.probes
    result = client.post(
        "/api/v1/ingestion/source-previews",
        json={"scope_id": str(env.scope["id"]), "root": "X:/escape"},
    )
    assert result.status_code == 422
    headers = {
        "Origin": "https://localhost:8443",
        "X-CSRF-Token": client.cookies.get("__Host-csrf"),
    }
    assert (
        client.post(
            "/api/v1/ingestion/source-previews", json={"scope_id": str(env.scope["id"])}
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/ingestion/source-previews",
            json={"scope_id": str(env.scope["id"]), "root": "X:/escape"},
            headers=headers,
        ).status_code
        == 422
    )
    assert env.storage.probes == initial
    created = client.post(
        "/api/v1/ingestion/source-previews",
        json={"scope_id": str(env.scope["id"])},
        headers=headers,
    )
    assert created.status_code == 201
    preview_id = created.json()["id"]
    stranger = env.identity.create_user(
        env.login.token,
        env.login.csrf_token,
        "http_super_" + uuid4().hex[:10],
        TEST_PASSWORD,
        is_superuser=True,
    )
    ordinary = env.identity.create_user(
        env.login.token, env.login.csrf_token, "http_user_" + uuid4().hex[:10], TEST_PASSWORD
    )
    with connect_database(env.settings) as db:
        for permission in ("sources.manage", "sources.explore"):
            db.execute(
                "INSERT INTO identity.user_permissions(user_id,permission_code) VALUES(%s,%s)",
                (ordinary.id, permission),
            )
    with TestClient(app, base_url="https://localhost:8443") as other_client:

        def sign_in(username):
            csrf = other_client.get("/api/v1/auth/csrf").json()["csrf_token"]
            assert (
                other_client.post(
                    "/api/v1/auth/login",
                    json={"username": username, "password": TEST_PASSWORD},
                    headers={"Origin": "https://localhost:8443", "X-CSRF-Token": csrf},
                ).status_code
                == 200
            )

        sign_in(stranger.username)
        assert (
            other_client.get("/api/v1/ingestion/source-previews/" + preview_id).status_code == 403
        )
        from uuid import UUID

        assert UUID(preview_id) in app.state.source_service.executions
        sign_in(ordinary.username)
        before_denied = env.storage.probes
        assert other_client.get("/api/v1/ingestion/source-bindings").status_code == 403
        assert before_denied == env.storage.probes
    assert client.get("/api/v1/ingestion/source-scopes/" + str(env.scope["id"])).status_code == 200
    assert (
        client.get("/api/v1/ingestion/fonds/" + str(env.fonds["id"]) + "/source-scopes")
        .json()[0]
        .get("prefix_components")
        is None
    )
    client.close()


def test_ordinary_misassigned_permissions_are_denied_before_source_io(env):
    user = env.identity.create_user(
        env.login.token, env.login.csrf_token, "ordinary_" + uuid4().hex[:10], TEST_PASSWORD
    )
    env.ingestion.grant(
        env.login.token, env.login.csrf_token, env.fonds["id"], user.id, True, REASON
    )
    with connect_database(env.settings) as connection:
        for permission in ("sources.manage", "sources.explore"):
            connection.execute(
                "INSERT INTO identity.user_permissions(user_id,permission_code) VALUES(%s,%s)",
                (user.id, permission),
            )
    login = env.identity.login(user.username, TEST_PASSWORD)
    probes = env.storage.probes
    for op in [
        lambda: env.service.bindings(login.token),
        lambda: env.service.scopes(login.token, env.fonds["id"]),
        lambda: env.service.directories(login.token, login.csrf_token, env.scope["id"], []),
        lambda: env.service.create_preview(login.token, login.csrf_token, env.scope["id"], []),
    ]:
        with pytest.raises(PermissionDenied):
            op()
    assert probes == env.storage.probes


def test_navigation_counts_all_entries_and_remembers_exclusions(env):
    env.service.settings = env.settings.model_copy(update={"source_step_entries": 2})
    env.storage.records = [
        dict(
            path_components=[],
            name="",
            kind="excluded",
            size_bytes=None,
            mtime_ns=None,
            reason="unsupported_name",
        ),
        dict(pdf(1), kind="file"),
        dict(
            path_components=["safe"],
            name="safe",
            kind="directory",
            size_bytes=None,
            mtime_ns=1,
            reason=None,
        ),
    ]
    page = env.service.directories(env.login.token, env.login.csrf_token, env.scope["id"], [])
    assert page["directories"] == [] and not page["enumeration_complete"] and page["partial"]
    page = env.service.directories(
        env.login.token, env.login.csrf_token, env.scope["id"], [], page["next_cursor"]
    )
    assert page["enumeration_complete"] and page["partial"] and page["reason"] == "unsupported_name"
    assert page["directories"][0]["path_components"] == ["safe"]
    row = start(env)
    row = step(env, row)
    row = step(env, row)
    assert (
        row["state"] == "finished" and row["coverage"] == "partial" and row["excluded_entries"] == 1
    )


def test_revocation_between_read_and_publish_discards_metadata_and_deactivation_is_offline(env):
    env.storage.records = [pdf()]
    row = start(env)

    def revoke():
        env.storage.on_yield = None
        env.service.revise_scope(
            env.login.token,
            env.login.csrf_token,
            env.scope["id"],
            1,
            "Revoked scope",
            env.scope["prefix_components"],
            "filename_v1",
            False,
            REASON,
        )

    env.storage.on_yield = revoke
    with pytest.raises(IdentityError):
        step(env, row)
    with connect_database(env.settings) as connection:
        assert (
            connection.execute(
                "SELECT count(*) AS n FROM ingestion.source_observations WHERE preview_id=%s",
                (row["id"],),
            ).fetchone()["n"]
            == 0
        )
    assert row["id"] not in env.service.executions
    env.storage.unavailable = True
    result = env.service.revise_source(
        env.login.token,
        env.login.csrf_token,
        env.source["id"],
        1,
        "Disabled source",
        "fixture",
        False,
        REASON,
    )
    assert result["active"] is False


def test_competing_starts_and_continues_do_not_duplicate_counts(env):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    def attempt():
        try:
            return start(env)
        except ConflictError:
            return None

    with ThreadPoolExecutor(max_workers=2) as executor:
        rows = list(executor.map(lambda _: attempt(), range(2)))
    assert sum(row is not None for row in rows) == 1
    row = next(row for row in rows if row is not None)
    entered, release = Event(), Event()
    env.storage.records = [pdf()]

    def block():
        entered.set()
        assert release.wait(5)

    env.storage.on_yield = block
    with ThreadPoolExecutor(max_workers=2) as executor:
        future = executor.submit(step, env, row)
        assert entered.wait(5)
        try:
            with pytest.raises(ConflictError):
                step(env, row)
        finally:
            release.set()
        result = future.result(timeout=10)
    assert result["regular_pdf_candidates"] == 1
    assert step(env, row) == result
    env.storage.on_yield = None
    env.storage.records = [pdf(i) for i in range(1001)]
    active = start(env)
    paused = step(env, active)
    assert paused["state"] == "paused"
    env.service.cancel_preview(env.login.token, env.login.csrf_token, active["id"])
    with pytest.raises(ConflictError):
        step(env, active)


def test_scope_overlap_cross_fonds_and_private_audit(env):
    other = env.ingestion.create_fonds(
        env.login.token,
        env.login.csrf_token,
        "Other synthetic fonds",
        "Z" + uuid4().hex[:10].upper(),
    )
    with pytest.raises(ConflictError):
        env.service.create_scope(
            env.login.token,
            env.login.csrf_token,
            other["id"],
            env.source["id"],
            "Overlapping scope",
            env.scope["prefix_components"],
            "not_checked",
            REASON,
        )
    with pytest.raises(ConflictError):
        env.service.revise_scope(
            env.login.token,
            env.login.csrf_token,
            env.scope["id"],
            99,
            "Stale",
            env.scope["prefix_components"],
            "filename_v1",
            True,
            REASON,
        )
    events = env.service.events(env.login.token, env.source["id"])
    assert events and all(event["reason"] == REASON for event in events)
    assert "X:/" not in str(events)
    with connect_database(env.settings) as connection:
        assert (
            connection.execute(
                "SELECT count(*) AS n FROM identity.audit_logs "
                "WHERE action LIKE 'sources.%%' AND reason=%s",
                (REASON,),
            ).fetchone()["n"]
            == 0
        )


def test_duplicate_codes_are_distinct_and_known_documents_are_fonds_scoped(env):
    from psycopg.types.json import Jsonb

    other = env.ingestion.create_fonds(
        env.login.token, env.login.csrf_token, "Other codes", "D" + uuid4().hex[:10].upper()
    )
    prefix = env.fonds["storage_key"]
    repeated, own, foreign = prefix + "REPEAT", prefix + "OWN", prefix + "FOREIGN"
    with connect_database(env.settings) as connection:
        for fonds, code in ((env.fonds, own), (other, foreign)):
            batch, item = uuid4(), uuid4()
            connection.execute(
                "INSERT INTO ingestion.batches(id,fonds_id,actor_id,state) "
                "VALUES(%s,%s,%s,'completed')",
                (batch, fonds["id"], env.identity.me(env.login.token).id),
            )
            connection.execute(
                "INSERT INTO ingestion.intake_items(id,batch_id,original_name,fingerprint,state) "
                "VALUES(%s,%s,%s,%s,'admitted')",
                (item, batch, code + ".pdf", Jsonb({"synthetic": True})),
            )
            connection.execute(
                "INSERT INTO ingestion.documents(id,fonds_id,item_id,code,sha256,"
                "size_bytes,pages,relative_path) VALUES(%s,%s,%s,%s,%s,42,1,%s)",
                (
                    uuid4(),
                    fonds["id"],
                    item,
                    code,
                    uuid4().hex * 2,
                    "synthetic/" + str(item) + ".pdf",
                ),
            )
    env.storage.records = [
        pdf(name=repeated + ".pdf"),
        pdf(name=repeated.lower() + ".pdf"),
        pdf(name=own + ".pdf"),
        pdf(name=foreign + ".pdf"),
    ]
    row = step(env, start(env))
    assert row["potential_duplicate_codes"] == 2
    entries = env.service.entries(env.login.token, env.login.csrf_token, row["id"])["entries"]
    assert [entry["potential_duplicate"] for entry in entries] == [True, True, True, False]


def test_reactivation_rechecks_scopes_hidden_by_inactive_parent_source(env):
    disabled = env.service.revise_source(
        env.login.token,
        env.login.csrf_token,
        env.source["id"],
        1,
        "Disabled source",
        "fixture",
        False,
        REASON,
    )
    assert disabled["active"] is False
    other_fonds = env.ingestion.create_fonds(
        env.login.token,
        env.login.csrf_token,
        "Other reactivation fonds",
        "R" + uuid4().hex[:10].upper(),
    )
    other_source = env.service.create_source(
        env.login.token, env.login.csrf_token, "Replacement source", "fixture", REASON
    )
    env.service.create_scope(
        env.login.token,
        env.login.csrf_token,
        other_fonds["id"],
        other_source["id"],
        "Replacement scope",
        env.scope["prefix_components"],
        "not_checked",
        REASON,
    )
    with pytest.raises(ConflictError):
        env.service.revise_source(
            env.login.token,
            env.login.csrf_token,
            env.source["id"],
            2,
            "Reactivated source",
            "fixture",
            True,
            REASON,
        )
    rows = env.service.sources(env.login.token, limit=100)
    assert next(row for row in rows if row["id"] == env.source["id"])["active"] is False
