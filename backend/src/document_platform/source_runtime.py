"""Lazy source composition: construction performs neither database nor origin I/O."""

from document_platform.application.identity.service import IdentityService
from document_platform.application.sources.service import SourceService
from document_platform.config import Settings
from document_platform.infrastructure.persistence.sources import SourceUnitOfWork
from document_platform.infrastructure.storage.sources import SourceStorage


def build_source_service(settings: Settings, identity: IdentityService) -> SourceService:
    return SourceService(SourceUnitOfWork(settings), identity, SourceStorage(settings), settings)
