"""Celery CLI entry point; validate deployment configuration before connecting."""

from document_platform.config import Settings
from document_platform.infrastructure.messaging.document_task import register_document_task
from document_platform.infrastructure.messaging.worker import create_celery

settings = Settings()
celery_app = create_celery(settings)
register_document_task(celery_app, settings)
