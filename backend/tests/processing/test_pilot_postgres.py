"""Pilot financial guard verified against real TLS SQL, with a fake provider only."""

import json
from datetime import UTC, datetime, timedelta
from uuid import UUID

from document_platform.infrastructure.ai.pilot import ApprovedPilotProvider
from document_platform.pilot_cli import describe
from document_platform.processing_runtime import build_processing_engine

from .test_postgres import admit
from .test_postgres import env as env  # noqa: F401


def test_descriptor_reports_completed_execution_and_frozen_model(env):
    payload, _, _ = admit(env, code="PILOT001")
    queued = describe(env.settings)
    assert queued["state"] == "queued" and queued["calls"] == 0
    worker = build_processing_engine(env.settings, env.provider)
    assert worker.process(payload) == "succeeded"
    current_settings = env.settings.model_copy(update={"ai_model": "different-future-model"})
    completed = describe(current_settings)
    assert completed["state"] == "succeeded" and completed["calls"] == 1
    assert completed["model"] == env.settings.ai_model
    assert completed["profile_id"] == queued["profile_id"]
    assert len(env.provider.calls) == 1


def test_comparison_selection_preserves_the_original_result(env):
    first, _, _ = admit(env, code="PILOT001")
    worker = build_processing_engine(env.settings, env.provider)
    assert worker.process(first) == "succeeded"
    original = describe(env.settings)
    second, _, _ = admit(env, code="PILOT002")
    comparison = describe(env.settings, "PILOT002")
    assert comparison["job_id"] != original["job_id"]
    assert comparison["document_id"] != original["document_id"]
    assert comparison["state"] == "queued" and comparison["calls"] == 0
    assert describe(env.settings) == original
    assert worker.process(second) == "succeeded"
    assert describe(env.settings, "PILOT002")["calls"] == 1
    assert describe(env.settings) == original
    assert len(env.provider.calls) == 2


def test_real_call_ledger_binds_approval_and_prevents_duplicate_provider_send(env, tmp_path):
    payload, _, _ = admit(env)
    job = UUID(payload["job_id"])
    with env.uow() as repo:
        document = repo.document(UUID(payload["document_id"]))
        profile = repo.active_profile(env.fonds["id"])
    path = tmp_path / "synthetic-approval.json"
    path.write_text(
        json.dumps(
            {
                "approved": True,
                "job_id": str(job),
                "document_sha256": document["sha256"],
                "profile_id": str(profile["id"]),
                "model": env.settings.ai_model,
                "budget_usd": "5",
                "expires_at": (datetime.now(UTC) + timedelta(minutes=30)).isoformat(),
                "approved_by": "Synthetic test; no paid service",
                "reason": "Offline guard verification",
                "price_reviewed_on": datetime.now(UTC).date().isoformat(),
            }
        ),
        encoding="utf-8",
    )
    guard_settings = env.settings.model_copy(
        update={
            "deployment": "pilot",
            "db_host": "postgres-pilot",
            "broker_vhost": "document_platform_pilot",
            "pilot_allow_paid": True,
            "pilot_approval_file": path,
            "ai_max_calls": 1,
            "ai_max_fragments": 1,
            "ai_max_output_tokens": 4096,
        }
    )
    guarded = ApprovedPilotProvider(guard_settings, env.uow, env.provider)
    # Transport remains the native synthetic SQL fixture; the delegate is always FakeProvider.
    worker = build_processing_engine(env.settings, guarded)
    worker.settings = guard_settings
    assert worker.process(payload) == "succeeded"
    assert worker.process(payload) == "succeeded"
    assert len(env.provider.calls) == 1
    with env.uow() as repo:
        calls = repo.calls(job)
        context = repo.call_context(calls[0]["id"])
        assert context["calls"] == 1 and context["pilot_calls"] == 1
        assert context["job_id"] == job and context["sha256"] == document["sha256"]
