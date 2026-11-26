"""Real Linux Celery delivery/ACK recovery with a fake provider and isolated test queues."""

import os
import signal
import subprocess
import sys
import time
from contextlib import suppress
from uuid import UUID, uuid4

import pytest
from kombu.entity import Exchange, Queue
from kombu.messaging import Producer

from document_platform.infrastructure.messaging.connection import broker_connection
from document_platform.infrastructure.messaging.intake import TASK
from document_platform.infrastructure.messaging.worker import create_celery

from .test_postgres import admit
from .test_postgres import env as env  # noqa: F401

pytestmark = pytest.mark.skipif(
    os.name == "nt" or os.environ.get("RUN_LINUX_WORKER") != "1",
    reason="Requires isolated Linux pilot checks, never a paid provider",
)


def wait_until(predicate, seconds=60):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.2)
    raise AssertionError("Synthetic Linux worker did not reach the expected state")


def publish(settings, queue_name, event):
    app = create_celery(settings)
    try:
        with broker_connection(settings) as connection, connection.channel() as channel:
            exchange = Exchange("document_platform.tasks", type="direct", durable=True)
            queue = Queue(queue_name, exchange=exchange, routing_key=queue_name, durable=True)
            message = app.amqp.create_task_message(
                str(event["id"]), TASK, args=(), kwargs=event["payload"], ignore_result=True
            )
            app.amqp.send_task_message(
                Producer(channel),
                TASK,
                message,
                exchange=exchange,
                routing_key=queue_name,
                queue=queue,
                declare=[queue],
                serializer="json",
                mandatory=True,
                retry=False,
            )
    finally:
        app.close()


@pytest.mark.parametrize("crash", [False, True])
def test_real_linux_delivery_and_requeue_after_process_loss(env, tmp_path, crash):
    assert env.settings.broker_vhost == "document_platform_pilot_checks"
    queue_name = "document_platform.pilot_test_" + uuid4().hex
    marker, sent = tmp_path / "ready", tmp_path / "sent"
    settings = env.settings
    child = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith("APP_") and k != "PILOT_TEST_WORKER_PASSWORD"
    }
    child.update(
        {
            "APP_DEPLOYMENT": "pilot",
            "APP_DB_HOST": settings.db_host,
            "APP_DB_PORT": str(settings.db_port),
            "APP_DB_NAME": settings.db_name,
            "APP_DB_USER": settings.db_user,
            "APP_DB_PASSWORD": settings.db_password.get_secret_value(),
            "APP_BROKER_HOST": settings.broker_host,
            "APP_BROKER_PORT": str(settings.broker_port),
            "APP_BROKER_VHOST": settings.broker_vhost,
            "APP_BROKER_USER": "pilot_checks_worker",
            "APP_BROKER_PASSWORD": os.environ["PILOT_TEST_WORKER_PASSWORD"],
            "APP_BROKER_TASK_QUEUE": queue_name,
            "APP_TLS_CA_FILE": str(settings.tls_ca_file),
            "APP_STORAGE_ROOT": str(settings.storage_root),
            "APP_AI_ENABLED": "false",
            "PILOT_TEST_READY_FILE": str(marker),
            "PILOT_TEST_SENT_FILE": str(sent),
            "PILOT_TEST_CRASH": "1" if crash else "0",
        }
    )
    log_path = tmp_path / "worker.log"
    with log_path.open("w") as log:
        worker = subprocess.Popen(
            [sys.executable, "-B", "-m", "deploy.pilot.test_worker"],
            env=child,
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        try:
            wait_until(lambda: marker.exists() or worker.poll() is not None)
            assert marker.exists(), "Test worker failed before ready; inspect protected worker.log"

            def producer(event):
                env.published.append(event)
                publish(settings, queue_name, event)

            env.runner.publish = producer
            payload, _, original = admit(env)
            job = UUID(payload["job_id"])

            def completed():
                with env.uow() as repo:
                    row = repo.execution(job)
                    return row and row["state"] in {"succeeded", "failed"}

            wait_until(completed)
            with env.uow() as repo:
                row = repo.execution(job)
                calls = repo.calls(job)
                assert len(calls) == 1
                if crash:
                    assert row["state"] == "failed"
                    assert row["reason"] == "provider_outcome_unknown"
                    assert calls[0]["state"] == "unknown" and repo.result(job) is None
                else:
                    assert row["state"] == "succeeded" and repo.result(job) is not None
            area = "failed" if crash else "success"
            assert next((settings.storage_root / "UFM" / area).iterdir()).read_bytes() == original

            def acknowledged():
                with broker_connection(settings) as connection, connection.channel() as channel:
                    status = Queue(queue_name)(channel).queue_declare(passive=True)
                    return status.message_count == 0

            wait_until(acknowledged)
        finally:
            with suppress(ProcessLookupError):
                os.killpg(worker.pid, signal.SIGTERM)
            try:
                worker.wait(timeout=15)
            except subprocess.TimeoutExpired:
                with suppress(ProcessLookupError):
                    os.killpg(worker.pid, signal.SIGKILL)
                worker.wait(timeout=5)
