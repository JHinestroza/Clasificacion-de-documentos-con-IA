"""Real PostgreSQL TLS execution, idempotency, file recovery and least privilege."""

import copy
import os
from types import SimpleNamespace
from uuid import UUID, uuid4

import psycopg
import pytest
from backend.tests.identity.conftest import TEST_PASSWORD, new_environment
from fastapi.testclient import TestClient
from pydantic import SecretStr
from pypdf import PdfWriter

from document_platform.application.processing.ports import Reply
from document_platform.domain.identity.models import PermissionDenied
from document_platform.domain.processing.models import ProcessingFault
from document_platform.infrastructure.persistence.database import connect_database
from document_platform.infrastructure.persistence.processing import ProcessingUnitOfWork
from document_platform.infrastructure.storage.intake import IntakeStorage
from document_platform.ingestion_runtime import build_ingestion_service, build_runner
from document_platform.main import create_app
from document_platform.processing_runtime import build_processing_engine, build_processing_service

from .conftest import sample


class FakeProvider:
    def __init__(self):
        self.calls = []
        self.fail_at = None
        self.cause = "provider_outcome_unknown"
        self.crash = False

    def analyze(self, profile, model, pages, call_id, *, pdf=None, fragments=None):
        self.calls.append({"ordinal": len(self.calls) + 1, "pages": pages, "id": call_id})
        if self.crash:
            raise KeyboardInterrupt("synthetic crash after request intent")
        if self.fail_at == len(self.calls):
            raise ProcessingFault(self.cause, 1)
        value = sample(profile)
        if fragments:
            value = copy.deepcopy(fragments[0])
            for key, row in value["fields"].items():
                row["pages"] = sorted(
                    {p for part in fragments for p in part["fields"][key]["pages"]}
                )
        return Reply(value, {"input_tokens": 10, "output_tokens": 8}, "req_synthetic")


def drain(runner):
    for _ in range(40):
        if not runner.step():
            return
    raise AssertionError("Synthetic intake remained busy")


@pytest.fixture
def env(tmp_path, profile):
    if os.environ.get("RUN_PG_INTEGRATION") != "1":
        pytest.skip("Real PostgreSQL integration requires RUN_PG_INTEGRATION=1")
    settings, identity, admin = new_environment()
    settings = settings.model_copy(
        update={
            "storage_root": tmp_path / "documents",
            "ai_enabled": True,
            "ai_api_key": SecretStr("sk-synthetic-not-a-real-key-2026"),
        }
    )
    login = identity.login(admin.username, TEST_PASSWORD)
    intake_service = build_ingestion_service(settings, identity)
    fonds = intake_service.create_fonds(login.token, login.csrf_token, "UFM", "UFM")
    service = build_processing_service(settings, identity)
    service.save_profile(
        login.token, login.csrf_token, fonds["id"], profile.model_dump(), "Synthetic profile"
    )
    storage = IntakeStorage(settings.storage_root)
    provider = FakeProvider()
    runner = build_runner(settings)
    published = []
    runner.publish = lambda event: published.append(event)
    return SimpleNamespace(
        settings=settings,
        identity=identity,
        admin=admin,
        login=login,
        fonds=fonds,
        intake=intake_service,
        service=service,
        storage=storage,
        runner=runner,
        provider=provider,
        published=published,
        uow=ProcessingUnitOfWork(settings),
    )


def admit(env, pages=1, invalid=False, *, code="CAB01"):
    path = env.storage.path(f"UFM/incoming/{code}.pdf")
    if invalid:
        path.write_bytes(b"synthetic invalid PDF")
    else:
        writer = PdfWriter()
        for _ in range(pages):
            writer.add_blank_page(width=100, height=100)
        with path.open("wb") as stream:
            writer.write(stream)
    data = path.read_bytes()
    batch = env.intake.start(env.login.token, env.login.csrf_token, env.fonds["id"])
    drain(env.runner)
    return (env.published[-1]["payload"] if not invalid else None), batch, data


def engine(env):
    return build_processing_engine(env.settings, env.provider)


def admit_batch_id(env, payload):
    return UUID(payload["batch_id"])


def failures(env):
    return env.service.failures(env.login.token, env.fonds["id"], 100, 0)


def test_completed_metadata_moves_once_and_duplicate_delivery_reuses_result(env):
    payload, batch, original = admit(env)
    assert engine(env).process(payload) == "succeeded"
    assert engine(env).process(payload) == "succeeded"
    assert len(env.provider.calls) == 1
    rows = env.service.documents(env.login.token, env.fonds["id"], 100, 0, "")
    assert len(rows) == 1 and rows[0]["state"] == "succeeded"
    result = env.service.result(env.login.token, rows[0]["id"], rows[0]["job_id"])
    assert result["result"]["fields"]["titulo"]["pages"] == [1]
    assert next((env.storage.root / "UFM/success").iterdir()).read_bytes() == original
    assert not list((env.storage.root / "UFM/processing").iterdir())
    assert failures(env) == []


def test_fragments_resume_after_transient_error_without_repeating_completed_call(env):
    env.settings = env.settings.model_copy(update={"ai_fragment_pages": 1})
    payload, _, _ = admit(env, pages=3)
    env.provider.fail_at = 2
    env.provider.cause = "provider_transient"
    assert engine(env).process(payload) == "waiting"
    with env.uow() as repo:
        assert repo.execution(UUID(payload["job_id"]))["state"] == "waiting"
        assert repo.calls(UUID(payload["job_id"]), 2)[0]["state"] == "rejected"
    with connect_database(env.settings) as connection:
        connection.execute("UPDATE processing.executions SET next_at=now()-interval '1 second'")
    assert engine(env).process(payload) == "succeeded"
    assert len(env.provider.calls) == 5  # 3 fragments + one rejected call + consolidation.
    with env.uow() as repo:
        calls = repo.calls(UUID(payload["job_id"]), 1)
        assert len(calls) == 1 and calls[0]["state"] == "completed"
    document = env.service.documents(env.login.token, env.fonds["id"], 10, 0, "")[0]
    value = env.service.result(env.login.token, document["id"], document["job_id"])["result"]
    assert value["fields"]["titulo"]["pages"] == [1, 2, 3]


def test_unknown_outcome_is_not_resent_and_dismiss_preserves_pdf_actor_and_reason(env):
    payload, _, original = admit(env)
    env.provider.fail_at = 1
    assert engine(env).process(payload) == "failed"
    assert engine(env).process(payload) == "failed"
    assert len(env.provider.calls) == 1
    row = failures(env)[0]
    assert row["reason"] == "provider_outcome_unknown"
    env.service.command_failure(
        env.login.token, env.login.csrf_token, row["id"], "dismiss", "Synthetic removal reason"
    )
    assert failures(env) == []
    assert next((env.storage.root / "UFM/failed").iterdir()).read_bytes() == original
    with env.uow() as repo:
        case = repo.failure(row["id"])
        assert case["state"] == "dismissed" and case["actor_id"] == env.admin.id
        assert case["action_reason"] == "Synthetic removal reason"
        assert repo.result(UUID(payload["job_id"])) is None


def test_retry_is_another_attempt_same_document_with_new_profile_snapshot(env, profile):
    payload, _, original = admit(env)
    env.provider.fail_at = 1
    assert engine(env).process(payload) == "failed"
    case = failures(env)[0]
    definition = profile.model_dump()
    definition["instructions"] += " Nueva versión ficticia."
    env.service.save_profile(
        env.login.token, env.login.csrf_token, env.fonds["id"], definition, "Version two"
    )
    result = env.service.command_failure(
        env.login.token, env.login.csrf_token, case["id"], "retry", "Authorized synthetic retry"
    )
    drain(env.runner)
    new_payload = env.published[-1]["payload"]
    assert new_payload["document_id"] == payload["document_id"]
    assert (
        new_payload["job_id"] != payload["job_id"]
        and str(result["job_id"]) == new_payload["job_id"]
    )
    assert engine(env).process(new_payload) == "succeeded"
    assert next((env.storage.root / "UFM/success").iterdir()).read_bytes() == original
    with env.uow() as repo:
        attempts = repo.executions(UUID(payload["document_id"]))
        assert [x["attempt"] for x in attempts] == [2, 1]
        assert attempts[0]["profile_version"] == 2 and attempts[1]["profile_version"] == 1
        assert repo.failure(case["id"])["state"] == "retried"
    assert env.intake.detail(env.login.token, admit_batch_id(env, payload))["counts"] == {
        "succeeded": 1
    }
    rows = env.intake.items(env.login.token, admit_batch_id(env, payload), 20, 0, "", "")
    assert len(rows) == 1 and rows[0]["job_state"] == "succeeded"


def test_admission_failure_retry_preserves_old_case_and_runs_validation_again(env):
    _, _, original = admit(env, invalid=True)
    case = failures(env)[0]
    assert case["stage"] == "admission"
    env.service.command_failure(
        env.login.token, env.login.csrf_token, case["id"], "retry", "Retry synthetic bad PDF"
    )
    drain(env.runner)
    cases = failures(env)
    assert len(cases) == 1 and cases[0]["id"] != case["id"]
    assert cases[0]["reason"] == "invalid_pdf" and not env.provider.calls
    assert next((env.storage.root / "UFM/failed").iterdir()).read_bytes() == original


def test_crash_after_request_intent_is_unknown_on_recovery(env):
    payload, _, _ = admit(env)
    env.provider.crash = True
    with pytest.raises(KeyboardInterrupt):
        engine(env).process(payload)
    env.provider.crash = False
    assert engine(env).process(payload) == "failed"
    assert len(env.provider.calls) == 1
    assert failures(env)[0]["reason"] == "provider_outcome_unknown"
    with env.uow() as repo:
        assert repo.calls(UUID(payload["job_id"]))[0]["state"] == "unknown"


def test_crash_after_filesystem_move_recovers_without_another_inference(env, monkeypatch):
    payload, _, original = admit(env)
    worker = engine(env)
    complete = worker.intake.complete_move

    def crash(*args):
        complete(*args)
        raise KeyboardInterrupt("synthetic exit after rename")

    monkeypatch.setattr(worker.intake, "complete_move", crash)
    with pytest.raises(KeyboardInterrupt):
        worker.process(payload)
    assert (
        env.service.result(env.login.token, UUID(payload["document_id"]), UUID(payload["job_id"]))[
            "result"
        ]
        is None
    )
    assert engine(env).process(payload) == "succeeded"
    assert len(env.provider.calls) == 1
    assert next((env.storage.root / "UFM/success").iterdir()).read_bytes() == original


def operator(env, permissions, grant=True):
    user = env.identity.create_user(
        env.login.token, env.login.csrf_token, "synthetic_reader", TEST_PASSWORD
    )
    env.identity.set_permissions(
        env.login.token,
        env.login.csrf_token,
        user.id,
        frozenset(permissions),
        "Synthetic scoped permissions",
    )
    if grant:
        env.intake.grant(
            env.login.token,
            env.login.csrf_token,
            env.fonds["id"],
            user.id,
            True,
            "Synthetic fonds access",
        )
    return user, env.identity.login(user.username, TEST_PASSWORD)


def test_http_metadata_needs_content_permission_and_profiles_need_superuser(env):
    payload, _, _ = admit(env)
    assert engine(env).process(payload) == "succeeded"
    _, login = operator(env, {"documents.read", "failed.read"})
    app = create_app(env.settings, identity=env.identity)
    with TestClient(app, base_url="https://localhost:8443") as client:
        csrf = client.get("/api/v1/auth/csrf").json()["csrf_token"]
        response = client.post(
            "/api/v1/auth/login",
            json={"username": "synthetic_reader", "password": TEST_PASSWORD},
            headers={"Origin": "https://localhost:8443", "X-CSRF-Token": csrf},
        )
        assert response.status_code == 200
        path = f"/api/v1/processing/documents/{payload['document_id']}"
        detail = client.get(path)
        assert detail.status_code == 200
        assert type(detail.json()["attempts"][0]["input_tokens"]) is int
        assert type(detail.json()["attempts"][0]["output_tokens"]) is int
        denied = client.get(path + f"/results/{payload['job_id']}")
        assert denied.status_code == 403 and "Reunión" not in denied.text
        assert client.get(f"/api/v1/processing/fonds/{env.fonds['id']}/profiles").status_code == 403
    with pytest.raises(PermissionDenied):
        env.service.result(login.token, UUID(payload["document_id"]), UUID(payload["job_id"]))


def test_unscoped_ids_and_tampered_task_binding_reveal_nothing(env):
    payload, _, _ = admit(env)
    _, login = operator(
        env, {"documents.read", "documents.content.read", "failed.read"}, grant=False
    )
    with pytest.raises(PermissionDenied):
        env.service.detail(login.token, UUID(payload["document_id"]))
    with pytest.raises(PermissionDenied):
        env.service.documents(login.token, env.fonds["id"], 20, 0, "")
    corrupted = dict(payload, fonds_id=str(uuid4()))
    assert engine(env).process(corrupted) == "ignored" and not env.provider.calls


def test_revoked_access_prevents_any_provider_call(env):
    payload, _, _ = admit(env)
    with connect_database(env.settings) as connection:
        connection.execute("UPDATE identity.users SET is_active=false WHERE id=%s", (env.admin.id,))
    assert engine(env).process(payload) == "failed" and not env.provider.calls
    with env.uow() as repo:
        assert repo.execution(UUID(payload["job_id"]))["reason"] == "access_revoked"


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE processing.profiles SET version=99",
        "UPDATE processing.results SET payload='{}'",
        "DELETE FROM processing.executions",
        "TRUNCATE processing.failures",
        "CREATE TABLE processing.unauthorized(id int)",
    ],
)
def test_runtime_cannot_rewrite_history_delete_or_administer_schema(env, statement):
    with (
        pytest.raises(psycopg.errors.InsufficientPrivilege),
        connect_database(env.settings) as connection,
    ):
        connection.execute(statement)


def test_duplicate_in_flight_message_does_not_start_a_second_provider_call(env):
    payload, _, _ = admit(env)
    original = env.provider.analyze
    seen = []

    def duplicate(*args, **kwargs):
        seen.append(engine(env).process(payload))
        return original(*args, **kwargs)

    env.provider.analyze = duplicate
    assert engine(env).process(payload) == "succeeded"
    assert seen == ["busy"] and len(env.provider.calls) == 1


def test_lost_lease_cannot_publish_and_recovery_does_not_resend_unknown_call(env):
    payload, _, _ = admit(env)
    original = env.provider.analyze

    def lose_lease(*args, **kwargs):
        reply = original(*args, **kwargs)
        with connect_database(env.settings) as connection:
            connection.execute("UPDATE processing.executions SET lease_token=%s", (uuid4(),))
        return reply

    env.provider.analyze = lose_lease
    assert engine(env).process(payload) == "lease_lost"
    with env.uow() as repo:
        assert repo.result(UUID(payload["job_id"])) is None
    env.provider.analyze = original
    assert engine(env).process(payload) == "failed"
    assert len(env.provider.calls) == 1


def test_access_revocation_after_first_fragment_stops_further_sends(env):
    admin_login = env.login
    user, login = operator(env, {"processing.start", "documents.read"})
    env.login = login
    env.settings = env.settings.model_copy(update={"ai_fragment_pages": 1})
    payload, _, _ = admit(env, pages=2)
    original = env.provider.analyze

    def revoke(*args, **kwargs):
        reply = original(*args, **kwargs)
        env.intake.grant(
            admin_login.token,
            admin_login.csrf_token,
            env.fonds["id"],
            user.id,
            False,
            "Synthetic revocation during request",
        )
        return reply

    env.provider.analyze = revoke
    assert engine(env).process(payload) == "failed"
    assert len(env.provider.calls) == 1
    with env.uow() as repo:
        assert repo.execution(UUID(payload["job_id"]))["reason"] == "access_revoked"
        assert repo.result(UUID(payload["job_id"])) is None
        assert repo.calls(UUID(payload["job_id"]))[0]["state"] == "completed"


def test_conflicting_target_is_preserved_and_metadata_is_not_published(env):
    payload, _, original = admit(env)
    target = env.storage.path("UFM/success/" + payload["job_id"] + ".pdf")
    target.write_bytes(b"unrelated synthetic content")
    assert engine(env).process(payload) == "blocked"
    assert target.read_bytes() == b"unrelated synthetic content"
    assert next((env.storage.root / "UFM/processing").iterdir()).read_bytes() == original
    with env.uow() as repo:
        assert repo.result(UUID(payload["job_id"])) is None
    assert failures(env)[0]["reason"] == "move_conflict"


def test_transient_retries_stop_at_three_calls(env):
    payload, _, _ = admit(env)
    original = env.provider.analyze

    def unavailable(*args, **kwargs):
        original(*args, **kwargs)
        raise ProcessingFault("provider_transient", 1)

    env.provider.analyze = unavailable
    for expected in ("waiting", "waiting", "failed"):
        assert engine(env).process(payload) == expected
        with connect_database(env.settings) as connection:
            connection.execute("UPDATE processing.executions SET next_at=now()-interval '1 second'")
    assert len(env.provider.calls) == 3
    assert failures(env)[0]["reason"] == "provider_transient"


def test_complete_plan_budget_rejection_happens_before_any_provider_send(env):
    env.settings = env.settings.model_copy(update={"ai_fragment_pages": 1, "ai_max_calls": 1})
    payload, _, _ = admit(env, pages=2)
    assert engine(env).process(payload) == "failed"
    assert not env.provider.calls and failures(env)[0]["reason"] == "call_budget"


def test_missing_required_metadata_preserves_artifact_but_never_publishes_result(env):
    payload, _, _ = admit(env)
    original = env.provider.analyze

    def incomplete(*args, **kwargs):
        reply = original(*args, **kwargs)
        reply.data["fields"]["titulo"] = {"value": None, "pages": []}
        return reply

    env.provider.analyze = incomplete
    assert engine(env).process(payload) == "failed"
    with env.uow() as repo:
        assert repo.result(UUID(payload["job_id"])) is None
        call = repo.calls(UUID(payload["job_id"]))[0]
        assert call["state"] == "completed" and call["artifact_path"]
    assert failures(env)[0]["reason"] == "missing_required_metadata"


def test_publication_failure_is_retained_and_blocks_after_ten_attempts(env, monkeypatch):
    from document_platform import processing_runtime as runtime

    payload, batch, _ = admit(env)
    env.provider.fail_at = 1
    assert engine(env).process(payload) == "failed"

    def unavailable(*args):
        raise ConnectionError("synthetic diagnostics must not escape")

    monkeypatch.setattr(runtime, "publish_failure", unavailable)
    for _ in range(10):
        assert runtime.publish_pending(env.settings)
        with connect_database(env.settings) as connection:
            connection.execute(
                "UPDATE processing.outbox SET available_at=now()-interval '1 second'"
            )
    with env.uow() as repo:
        row = repo.connection.execute("SELECT state,attempts FROM processing.outbox").fetchone()
        assert row["state"] == "blocked" and row["attempts"] == 10
    assert not runtime.publish_pending(env.settings)
    assert env.intake.detail(env.login.token, batch["id"])["blocked_publications"] == 1
    env.intake.command(
        env.login.token,
        env.login.csrf_token,
        batch["id"],
        "retry-publication",
        "Synthetic broker restored",
    )
    sent = []
    monkeypatch.setattr(runtime, "publish_failure", lambda *args: sent.append(args[1]))
    assert runtime.publish_pending(env.settings) and len(sent) == 1
    assert env.intake.detail(env.login.token, batch["id"])["blocked_publications"] == 0
    assert len(env.provider.calls) == 1


@pytest.mark.skipif(
    os.environ.get("RUN_RABBIT_INGESTION") != "1", reason="Requires synthetic AMQPS integration"
)
def test_real_amqps_message_drives_handler_and_failure_notice_has_ids_only(env):
    from kombu.entity import Exchange, Queue

    from document_platform.infrastructure.messaging.connection import broker_connection
    from document_platform.infrastructure.messaging.intake import TEST_QUEUE, publish_intake
    from document_platform.infrastructure.messaging.processing import publish_failure

    def publish(event):
        env.published.append(event)
        publish_intake(env.settings, event)

    env.runner.publish = publish
    payload, _, original = admit(env)
    parked = []
    with broker_connection(env.settings) as connection, connection.channel() as channel:
        queue = Queue(
            TEST_QUEUE,
            exchange=Exchange("document_platform.tasks", type="direct", durable=True),
            routing_key=TEST_QUEUE,
            durable=True,
        )(channel)
        found = None
        try:
            for _ in range(200):
                message = queue.get(no_ack=False, accept=["json"])
                if message is None:
                    break
                body = message.payload
                if (
                    isinstance(body, list)
                    and len(body) == 3
                    and isinstance(body[1], dict)
                    and (body[1].get("event_id") == payload["event_id"])
                ):
                    found = message
                    break
                parked.append(message)
            assert found is not None, "Own synthetic message not received"
            assert found.headers["task"] == "document_platform.process_document.v1"
            kwargs = found.payload[1]
            assert set(kwargs) == set(payload)
            for key, value in kwargs.items():
                if key != "version":
                    UUID(value)
            assert engine(env).process(kwargs) == "succeeded"
            found.ack()
            found = None
            assert next((env.storage.root / "UFM/success").iterdir()).read_bytes() == original

            notice_id = uuid4()
            notice_payload = dict(payload, event_id=str(notice_id), reason="invalid_metadata")
            publish_failure(env.settings, {"id": notice_id, "payload": notice_payload})
            receipt = None
            for _ in range(200):
                message = queue.get(no_ack=False, accept=["json"])
                if message is None:
                    break
                body = message.payload
                if isinstance(body, dict) and body.get("event_id") == str(notice_id):
                    receipt = message
                    break
                parked.append(message)
            assert receipt is not None, "Own synthetic failure notification not received"
            body = receipt.payload
            assert set(body) == {*payload, "reason"}
            assert body["reason"] == "invalid_metadata"
            receipt.ack()
        finally:
            if found is not None:
                found.reject(requeue=True)
            for message in parked:
                message.reject(requeue=True)
