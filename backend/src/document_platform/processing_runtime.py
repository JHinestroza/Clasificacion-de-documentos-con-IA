"""Compose processing components. No inference, SQL or broker I/O happens at import."""

from collections.abc import Iterator
from contextlib import contextmanager

from document_platform.application.identity.service import IdentityService
from document_platform.application.processing.engine import ProcessingEngine
from document_platform.application.processing.ports import Provider
from document_platform.application.processing.service import ProcessingService
from document_platform.config import Settings
from document_platform.domain.processing.models import Record
from document_platform.infrastructure.ai.openai import OpenAIProvider
from document_platform.infrastructure.messaging.intake import publish_intake
from document_platform.infrastructure.messaging.processing import publish_failure
from document_platform.infrastructure.persistence.processing import ProcessingUnitOfWork
from document_platform.infrastructure.storage.intake import IntakeStorage
from document_platform.infrastructure.storage.processing import ProcessingStorage


def build_processing_service(settings: Settings, identity: IdentityService) -> ProcessingService:
    return ProcessingService(ProcessingUnitOfWork(settings), identity, settings)


def build_processing_engine(
    settings: Settings, provider: Provider | None = None
) -> ProcessingEngine:
    uow = ProcessingUnitOfWork(settings)
    artifacts = ProcessingStorage(settings)

    @contextmanager
    def lock() -> Iterator[bool]:
        with uow.runner_lock() as database_locked:
            if not database_locked:
                yield False
                return
            with artifacts.worker_lock() as files_locked:
                yield files_locked

    selected = provider or OpenAIProvider(settings)
    if provider is None and settings.deployment == "pilot":
        from document_platform.infrastructure.ai.pilot import ApprovedPilotProvider

        selected = ApprovedPilotProvider(settings, uow, selected)
    return ProcessingEngine(
        uow,
        IntakeStorage(settings.storage_root),
        artifacts,
        selected,
        lock,
        settings,
    )


def publish_pending(settings: Settings) -> bool:
    """Publish at most one durable notice/retry; does not consume tasks or call AI."""
    uow = ProcessingUnitOfWork(settings)
    with uow() as repo:
        notice = repo.notice()
    if notice is None:
        return False
    try:
        if notice["kind"] == "task":
            publish_intake(settings, notice)
        else:
            publish_failure(settings, notice)
    except Exception:
        success = False
    else:
        success = True
    with uow() as repo:
        repo.settle_notice(notice["id"], success)
    return True


def handle_document(settings: Settings, payload: Record) -> str:
    """Transport callback; Linux worker lifecycle/ACK integration is verified in FINAL."""
    return build_processing_engine(settings).process(payload)
