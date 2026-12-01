"""Thin superuser-only HTTP contracts for authorized source metadata."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.security import APIKeyCookie
from pydantic import Field, StrictBool, StrictInt

from document_platform.api.identity import (
    InputModel,
    cookie_names,
    csrf_token,
    invoke,
    no_cache,
    session_token,
)
from document_platform.application.identity.service import IdentityService
from document_platform.application.sources.service import SourceService
from document_platform.config import Settings
from document_platform.domain.ingestion.models import Record


class SourceInput(InputModel):
    label: str = Field(min_length=1, max_length=100)
    binding_ref: str = Field(min_length=1, max_length=64)
    reason: str = Field(min_length=3, max_length=500)


class SourceRevisionInput(SourceInput):
    expected_revision: StrictInt = Field(ge=1)
    active: StrictBool


class ScopeInput(InputModel):
    label: str = Field(min_length=1, max_length=100)
    prefix_components: list[str] = Field(max_length=128)
    code_convention: str = Field(default="not_checked", max_length=32)
    reason: str = Field(min_length=3, max_length=500)


class ScopeCreateInput(ScopeInput):
    source_id: UUID


class ScopeRevisionInput(ScopeInput):
    expected_revision: StrictInt = Field(ge=1)
    active: StrictBool


class DirectoryInput(InputModel):
    path_components: list[str] = Field(default_factory=list, max_length=128)
    cursor: str | None = Field(default=None, min_length=1, max_length=200)
    limit: StrictInt = Field(default=20, ge=1, le=100)


class PreviewInput(InputModel):
    scope_id: UUID
    path_components: list[str] = Field(default_factory=list, max_length=128)
    series_id: UUID | None = None


class ContinueInput(InputModel):
    cursor: str = Field(min_length=1, max_length=200)


class EntriesInput(InputModel):
    cursor: str | None = Field(default=None, min_length=1, max_length=200)
    limit: StrictInt = Field(default=20, ge=1, le=100)


class EmptyInput(InputModel):
    pass


def sources_router(
    service: SourceService, identity: IdentityService, settings: Settings
) -> APIRouter:
    router = APIRouter(
        prefix="/api/v1/ingestion",
        tags=["sources"],
        dependencies=[
            Depends(no_cache),
            Depends(
                APIKeyCookie(
                    name=cookie_names(settings)[0], scheme_name="sessionCookie", auto_error=False
                )
            ),
        ],
    )

    def csrf(request: Request) -> str:
        return csrf_token(request, identity, settings)

    @router.get("/source-bindings")
    def bindings(request: Request) -> list[Record]:
        return invoke(lambda: service.bindings(session_token(request)))

    @router.get("/sources")
    def sources(
        request: Request,
        limit: int = Query(20, ge=1, le=100),
        offset: int = Query(0, ge=0, le=1000000),
    ) -> list[Record]:
        return invoke(lambda: service.sources(session_token(request), limit, offset))

    @router.post("/sources", status_code=201)
    def create_source(body: SourceInput, request: Request) -> Record:
        value = csrf(request)
        return invoke(
            lambda: service.create_source(
                session_token(request), value, body.label, body.binding_ref, body.reason
            )
        )

    @router.post("/sources/{source_id}/revisions")
    def revise_source(source_id: UUID, body: SourceRevisionInput, request: Request) -> Record:
        value = csrf(request)
        return invoke(
            lambda: service.revise_source(
                session_token(request),
                value,
                source_id,
                body.expected_revision,
                body.label,
                body.binding_ref,
                body.active,
                body.reason,
            )
        )

    @router.get("/sources/{source_id}/events")
    def events(
        source_id: UUID,
        request: Request,
        limit: int = Query(20, ge=1, le=100),
        offset: int = Query(0, ge=0, le=1000000),
    ) -> list[Record]:
        return invoke(lambda: service.events(session_token(request), source_id, limit, offset))

    @router.get("/fonds/{fonds_id}/source-scopes")
    def scopes(
        fonds_id: UUID,
        request: Request,
        limit: int = Query(20, ge=1, le=100),
        offset: int = Query(0, ge=0, le=1000000),
        include_inactive: bool = False,
    ) -> list[Record]:
        return invoke(
            lambda: service.scopes(
                session_token(request), fonds_id, limit, offset, include_inactive
            )
        )

    @router.get("/source-scopes/{scope_id}")
    def detail(scope_id: UUID, request: Request) -> Record:
        return invoke(lambda: service.scope_detail(session_token(request), scope_id))

    @router.post("/fonds/{fonds_id}/source-scopes", status_code=201)
    def create_scope(fonds_id: UUID, body: ScopeCreateInput, request: Request) -> Record:
        value = csrf(request)
        return invoke(
            lambda: service.create_scope(
                session_token(request),
                value,
                fonds_id,
                body.source_id,
                body.label,
                body.prefix_components,
                body.code_convention,
                body.reason,
            )
        )

    @router.post("/source-scopes/{scope_id}/revisions")
    def revise_scope(scope_id: UUID, body: ScopeRevisionInput, request: Request) -> Record:
        value = csrf(request)
        return invoke(
            lambda: service.revise_scope(
                session_token(request),
                value,
                scope_id,
                body.expected_revision,
                body.label,
                body.prefix_components,
                body.code_convention,
                body.active,
                body.reason,
            )
        )

    @router.post("/source-scopes/{scope_id}/directories/list")
    def directories(scope_id: UUID, body: DirectoryInput, request: Request) -> Record:
        value = csrf(request)
        return invoke(
            lambda: service.directories(
                session_token(request),
                value,
                scope_id,
                body.path_components,
                body.cursor,
                body.limit,
            )
        )

    @router.post("/source-previews", status_code=201)
    def create_preview(body: PreviewInput, request: Request) -> Record:
        value = csrf(request)
        return invoke(
            lambda: service.create_preview(
                session_token(request), value, body.scope_id, body.path_components, body.series_id
            )
        )

    @router.get("/source-previews/{preview_id}")
    def preview(preview_id: UUID, request: Request) -> Record:
        return invoke(lambda: service.preview(session_token(request), preview_id))

    @router.post("/source-previews/{preview_id}/continue")
    def continue_preview(preview_id: UUID, body: ContinueInput, request: Request) -> Record:
        value = csrf(request)
        return invoke(
            lambda: service.continue_preview(session_token(request), value, preview_id, body.cursor)
        )

    @router.post("/source-previews/{preview_id}/cancel")
    def cancel(preview_id: UUID, body: EmptyInput, request: Request) -> Record:
        value = csrf(request)
        return invoke(lambda: service.cancel_preview(session_token(request), value, preview_id))

    @router.post("/source-previews/{preview_id}/entries/list")
    def entries(preview_id: UUID, body: EntriesInput, request: Request) -> Record:
        value = csrf(request)
        return invoke(
            lambda: service.entries(
                session_token(request), value, preview_id, body.cursor, body.limit
            )
        )

    return router
