"""Thin authenticated HTTP contracts for intake. Rules and transactions live in use cases."""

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
from document_platform.application.ingestion.service import IngestionService
from document_platform.config import Settings
from document_platform.domain.ingestion.models import Record


class FondsInput(InputModel):
    name: str = Field(min_length=1, max_length=100)
    storage_key: str = Field(min_length=1, max_length=64)


class ReasonInput(InputModel):
    reason: str = Field(min_length=3, max_length=500)


class GrantInput(ReasonInput):
    enabled: StrictBool


class BatchInput(InputModel):
    fonds_id: UUID


class SeriesCreateInput(ReasonInput):
    name: str = Field(min_length=1, max_length=200)


class SeriesRevisionInput(SeriesCreateInput):
    expected_revision: StrictInt = Field(ge=0)
    active: StrictBool


class ContextInput(ReasonInput):
    expected_revision: StrictInt = Field(ge=0)
    series_id: UUID | None
    box_number: str | None = Field(min_length=1, max_length=100)
    folder_number: str | None = Field(min_length=1, max_length=100)
    folder_name: str | None = Field(min_length=1, max_length=255)
    document_number: str | None = Field(min_length=1, max_length=100)


def ingestion_router(
    service: IngestionService, identity: IdentityService, settings: Settings
) -> APIRouter:
    router = APIRouter(
        prefix="/api/v1/ingestion",
        tags=["ingestion"],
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

    @router.get("/fonds")
    def fonds(request: Request) -> list[Record]:
        return invoke(lambda: service.fonds(session_token(request)))

    @router.post("/fonds", status_code=201)
    def create_fonds(body: FondsInput, request: Request) -> Record:
        value = csrf(request)
        return invoke(
            lambda: service.create_fonds(session_token(request), value, body.name, body.storage_key)
        )

    @router.get("/fonds/{fonds_id}/members")
    def members(fonds_id: UUID, request: Request) -> list[Record]:
        return invoke(lambda: service.members(session_token(request), fonds_id))

    @router.put("/fonds/{fonds_id}/members/{user_id}")
    def grant(fonds_id: UUID, user_id: UUID, body: GrantInput, request: Request) -> Record:
        value = csrf(request)
        return invoke(
            lambda: service.grant(
                session_token(request), value, fonds_id, user_id, body.enabled, body.reason
            )
        )

    @router.get("/fonds/{fonds_id}/batches")
    def batches(
        fonds_id: UUID,
        request: Request,
        limit: int = Query(default=20, ge=1, le=100),
        offset: int = Query(default=0, ge=0, le=1000000),
    ) -> list[Record]:
        return invoke(lambda: service.batches(session_token(request), fonds_id, limit, offset))

    @router.post("/batches", status_code=201)
    def start(body: BatchInput, request: Request) -> Record:
        value = csrf(request)
        return invoke(lambda: service.start(session_token(request), value, body.fonds_id))

    @router.get("/batches/{batch_id}")
    def detail(batch_id: UUID, request: Request) -> Record:
        return invoke(lambda: service.detail(session_token(request), batch_id))

    @router.post("/batches/{batch_id}/{command}")
    def command(batch_id: UUID, command: str, body: ReasonInput, request: Request) -> Record:
        value = csrf(request)
        return invoke(
            lambda: service.command(session_token(request), value, batch_id, command, body.reason)
        )

    @router.get("/batches/{batch_id}/items")
    def items(
        batch_id: UUID,
        request: Request,
        limit: int = Query(default=20, ge=1, le=100),
        offset: int = Query(default=0, ge=0, le=1000000),
        search: str = Query(default="", max_length=100),
        state: str = Query(default="", max_length=24),
    ) -> list[Record]:
        return invoke(
            lambda: service.items(session_token(request), batch_id, limit, offset, search, state)
        )

    @router.get("/batches/{batch_id}/events")
    def events(
        batch_id: UUID,
        request: Request,
        limit: int = Query(default=20, ge=1, le=100),
        offset: int = Query(default=0, ge=0, le=1000000),
    ) -> list[Record]:
        return invoke(lambda: service.events(session_token(request), batch_id, limit, offset))

    @router.get("/fonds/{fonds_id}/series")
    def series(
        fonds_id: UUID,
        request: Request,
        limit: int = Query(default=20, ge=1, le=100),
        offset: int = Query(default=0, ge=0, le=1000000),
    ) -> list[Record]:
        return invoke(lambda: service.series(session_token(request), fonds_id, limit, offset))

    @router.post("/fonds/{fonds_id}/series", status_code=201)
    def create_series(fonds_id: UUID, body: SeriesCreateInput, request: Request) -> Record:
        value = csrf(request)
        return invoke(
            lambda: service.create_series(
                session_token(request),
                value,
                fonds_id,
                body.name,
                body.reason,
            )
        )

    @router.post("/series/{series_id}/revisions")
    def revise_series(series_id: UUID, body: SeriesRevisionInput, request: Request) -> Record:
        value = csrf(request)
        return invoke(
            lambda: service.revise_series(
                session_token(request),
                value,
                series_id,
                body.expected_revision,
                body.name,
                body.active,
                body.reason,
            )
        )

    @router.get("/series/{series_id}/revisions")
    def series_revisions(
        series_id: UUID,
        request: Request,
        limit: int = Query(default=20, ge=1, le=100),
        offset: int = Query(default=0, ge=0, le=1000000),
    ) -> list[Record]:
        return invoke(
            lambda: service.series_revisions(session_token(request), series_id, limit, offset)
        )

    @router.get("/documents/{document_id}/context")
    def context(document_id: UUID, request: Request) -> Record:
        return invoke(lambda: service.context(session_token(request), document_id))

    @router.put("/documents/{document_id}/context")
    def update_context(document_id: UUID, body: ContextInput, request: Request) -> Record:
        value = csrf(request)
        fields = body.model_dump(exclude={"expected_revision", "reason"})
        return invoke(
            lambda: service.update_context(
                session_token(request),
                value,
                document_id,
                body.expected_revision,
                fields,
                body.reason,
            )
        )

    @router.get("/documents/{document_id}/context/revisions")
    def context_revisions(
        document_id: UUID,
        request: Request,
        limit: int = Query(default=20, ge=1, le=100),
        offset: int = Query(default=0, ge=0, le=1000000),
    ) -> list[Record]:
        return invoke(
            lambda: service.context_revisions(
                session_token(request),
                document_id,
                limit,
                offset,
            )
        )

    return router
