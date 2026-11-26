"""Register the document callback; real Celery worker execution is Linux-only."""

import os
from typing import Any

from celery import Celery, Task

from document_platform.config import Settings
from document_platform.infrastructure.messaging.intake import TASK
from document_platform.processing_runtime import handle_document


def register_document_task(app: Celery, settings: Settings) -> None:
    """Preserve late-ACK delivery through outages; paid/provider limits live in the engine."""
    if os.name == "nt":
        raise RuntimeError("Document Celery workers require Linux")
    if not settings.ai_enabled:
        raise RuntimeError("Enable the configured AI engine before starting the Linux worker")

    def process(task: Task, **payload: Any) -> str:
        try:
            state = handle_document(settings, payload)
        except Exception:
            raise task.retry(
                exc=RuntimeError("processing_unavailable"), countdown=30, max_retries=None
            ) from None
        if state == "busy":
            # Another document may hold the global lock for more than one retry window.
            # Preserve this delivery until a slot is available, without calling the provider.
            raise task.retry(exc=RuntimeError("processing_busy"), countdown=30, max_retries=None)
        if state in {"lease_lost", "disabled"}:
            raise task.retry(
                exc=RuntimeError("processing_deferred"), countdown=30, max_retries=None
            )
        return state

    app.task(
        name=TASK,
        bind=True,
        shared=False,
        acks_late=True,
        reject_on_worker_lost=True,
        max_retries=None,
        ignore_result=True,
        store_errors_even_if_ignored=False,
    )(process)
