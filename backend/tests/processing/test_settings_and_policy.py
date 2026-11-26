"""Secret redaction, producer least privilege and unsupported worker guards."""

import copy
import logging
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from document_platform.config import Settings
from document_platform.infrastructure.messaging import document_task
from scripts.prepare_ingestion_rabbitmq import READ, expanded_definitions
from scripts.prepare_processing_rabbitmq import processing_definitions
from scripts.prepare_rabbitmq_local import definitions


def test_ai_defaults_disabled_and_key_redacted(settings_values, caplog, monkeypatch):
    assert not Settings(**settings_values).ai_enabled
    key = "sk-synthetic-private-value-2026"
    monkeypatch.setenv("PYDANTIC_SETTINGS_DEBUG", "true")
    with caplog.at_level(logging.DEBUG):
        value = Settings(**(settings_values | {"ai_api_key": key, "ai_enabled": True}))
    assert "ai_api_key" not in value.model_dump()
    assert key not in repr(value) + value.model_dump_json() + caplog.text
    with pytest.raises(ValidationError) as caught:
        Settings(**(settings_values | {"ai_enabled": True}))
    assert key not in str(caught.value)
    with pytest.raises(ValidationError):
        Settings(**(settings_values | {"ai_model": "https://unapproved.example/model"}))


def test_processing_grants_preserve_identity_and_cannot_be_downgraded(settings):
    before = expanded_definitions(settings, definitions(settings))
    result = processing_definitions(settings, before)
    assert result["users"] == before["users"]
    policy = result["permissions"][0]
    assert policy["configure"] == policy["write"]
    assert policy["read"] == READ and "failed" not in READ
    assert policy["write"] == (
        r"^document_platform[.](integration|tasks|processing|ingestion_test|failed)$"
    )
    assert processing_definitions(settings, result) == result
    assert expanded_definitions(settings, result) == result
    unsafe = copy.deepcopy(result)
    unsafe["permissions"][0]["read"] = ".*"
    with pytest.raises(ValueError):
        processing_definitions(settings, unsafe)


def test_busy_delivery_is_deferred_without_losing_it_or_sending_content(ai_settings, monkeypatch):
    from celery.exceptions import Retry

    monkeypatch.setattr(document_task, "os", SimpleNamespace(name="posix"))
    app = Mock()
    registered = []
    app.task.side_effect = lambda **options: lambda handler: registered.append(handler)
    handler = Mock(return_value="busy")
    monkeypatch.setattr(document_task, "handle_document", handler)
    document_task.register_document_task(app, ai_settings)
    delivery = Mock()
    delivery.retry.side_effect = Retry("synthetic deferred delivery")
    with pytest.raises(Retry):
        registered[0](delivery, version=1)
    assert delivery.retry.call_args.kwargs["max_retries"] is None
    assert "processing_busy" in str(delivery.retry.call_args.kwargs["exc"])
    assert handler.call_count == 1


@pytest.mark.parametrize("outcome", ["busy", "lease_lost", "disabled", "infrastructure"])
def test_celery_preserves_delivery_after_many_infrastructure_retries(
    ai_settings, monkeypatch, outcome
):
    from celery.exceptions import Retry

    from document_platform.infrastructure.messaging.intake import TASK
    from document_platform.infrastructure.messaging.worker import create_celery

    monkeypatch.setattr(document_task, "os", SimpleNamespace(name="posix"))
    handler = Mock(return_value=outcome)
    private_error = "synthetic-private-connection-error"
    if outcome == "infrastructure":
        handler.side_effect = RuntimeError(private_error)
    monkeypatch.setattr(document_task, "handle_document", handler)
    app = create_celery(ai_settings)
    try:
        document_task.register_document_task(app, ai_settings)
        task = app.tasks[TASK]
        assert task.acks_late and task.reject_on_worker_lost
        # The real Celery retry implementation must survive its default limit of three.
        # Eager request context prevents publication; invoke run directly to avoid recursion.
        task.push_request(
            called_directly=False,
            is_eager=True,
            retries=50,
            args=(),
            kwargs={"version": 1},
            delivery_info={},
        )
        try:
            with pytest.raises(Retry) as caught:
                task.run(version=1)
            assert private_error not in str(caught.value)
            assert handler.call_count == 1
        finally:
            task.pop_request()
    finally:
        app.close()


def test_document_task_refuses_windows_or_disabled_ai(settings, monkeypatch):
    monkeypatch.setattr(document_task, "os", SimpleNamespace(name="nt"))
    with pytest.raises(RuntimeError, match="Linux"):
        document_task.register_document_task(Mock(), settings)
    monkeypatch.setattr(document_task, "os", SimpleNamespace(name="posix"))
    with pytest.raises(RuntimeError, match="Enable"):
        document_task.register_document_task(Mock(), settings)
