"""Explicit Linux-only paid-pilot entry; never starts on a merely funded API key."""

import os

from document_platform.config import Settings
from document_platform.infrastructure.ai.pilot import read_approval
from document_platform.infrastructure.messaging.document_task import register_document_task
from document_platform.infrastructure.messaging.worker import create_celery


def main() -> None:
    try:
        settings = Settings()
        if (
            os.name == "nt"
            or settings.deployment != "pilot"
            or settings.db_host != "postgres-pilot"
            or settings.broker_vhost != "document_platform_pilot"
            or not settings.pilot_allow_paid
            or not settings.ai_enabled
        ):
            raise ValueError
        read_approval(settings.pilot_approval_file)
    except Exception:
        raise SystemExit("Pilot locked: a fresh explicit payment approval is required.") from None
    app = create_celery(settings)
    register_document_task(app, settings)
    app.worker_main(
        [
            "worker",
            "--loglevel=WARNING",
            "--concurrency=1",
            "--prefetch-multiplier=1",
            "--without-mingle",
            "--without-gossip",
            "--without-heartbeat",
            "--pidfile=/tmp/pilot-worker.pid",
        ]
    )


if __name__ == "__main__":
    main()
