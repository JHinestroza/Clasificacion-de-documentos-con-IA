"""Test-image-only worker: explicit FakeProvider, dedicated test queues and no real API key."""

import os
import re
from pathlib import Path

from celery.signals import worker_ready
from pydantic import SecretStr

from backend.tests.processing.test_postgres import FakeProvider
from document_platform.config import Settings
from document_platform.infrastructure.messaging import document_task
from document_platform.infrastructure.messaging.worker import create_celery
from document_platform.processing_runtime import build_processing_engine

settings = Settings()
if (
    os.name == "nt"
    or not settings.db_name.startswith("document_platform_test_")
    or settings.broker_vhost != "document_platform_pilot_checks"
    or re.fullmatch(r"document_platform[.]pilot_test_[a-f0-9]{32}", settings.broker_task_queue)
    is None
    or settings.ai_api_key is not None
):
    raise SystemExit("Synthetic worker isolation required.")
settings = settings.model_copy(
    update={
        "ai_enabled": True,
        "ai_api_key": SecretStr("synthetic-no-paid-access"),
    }
)
sent = Path(os.environ["PILOT_TEST_SENT_FILE"])


class SyntheticProvider(FakeProvider):
    def analyze(self, *args, **kwargs):
        if os.environ.get("PILOT_TEST_CRASH") == "1" and not sent.exists():
            sent.write_text("synthetic committed intent")
            os._exit(3)
        return super().analyze(*args, **kwargs)


document_task.handle_document = lambda current, payload: build_processing_engine(
    current, SyntheticProvider()
).process(payload)


@worker_ready.connect(weak=False)
def ready(**kwargs):
    Path(os.environ["PILOT_TEST_READY_FILE"]).write_text("ready")


app = create_celery(settings)
document_task.register_document_task(app, settings)
app.worker_main(
    [
        "worker",
        "--loglevel=WARNING",
        "--concurrency=1",
        "--prefetch-multiplier=1",
        "--without-mingle",
        "--without-gossip",
        "--without-heartbeat",
    ]
)
