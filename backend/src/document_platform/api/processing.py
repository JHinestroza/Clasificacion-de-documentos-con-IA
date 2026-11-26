"""Thin HTTPS routes for profiles, completed metadata and failure actions."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.security import APIKeyCookie

from document_platform.api.identity import (
    cookie_names,
    csrf_token,
    invoke,
    no_cache,
    session_token,
)
from document_platform.api.ingestion import ReasonInput
from document_platform.application.identity.service import IdentityService
from document_platform.application.processing.service import ProcessingService
from document_platform.config import Settings
from document_platform.domain.processing.models import Profile, Record


class ProfileInput(ReasonInput):
    definition: Profile


def processing_router(
    service: ProcessingService,
    identity: IdentityService,
    settings: Settings,
) -> APIRouter:
    router = APIRouter(
        prefix="/api/v1/processing",
        tags=["processing"],
        dependencies=[
            Depends(no_cache),
            Depends(
                APIKeyCookie(
                    name=cookie_names(settings)[0], scheme_name="sessionCookie", auto_error=False
                )
            ),
        ],
    )

    @router.get("/template")
    def template(request: Request) -> Record:
        return invoke(lambda: service.template(session_token(request)))

    @router.get("/overview")
    def overview(request: Request) -> Record:
        return invoke(lambda: service.overview(session_token(request)))

    @router.get("/fonds/{fonds_id}/profiles")
    def profiles(fonds_id: UUID, request: Request) -> list[Record]:
        return invoke(lambda: service.profiles(session_token(request), fonds_id))

    @router.post("/fonds/{fonds_id}/profiles", status_code=201)
    def save_profile(fonds_id: UUID, body: ProfileInput, request: Request) -> Record:
        csrf = csrf_token(request, identity, settings)
        return invoke(
            lambda: service.save_profile(
                session_token(request), csrf, fonds_id, body.definition.model_dump(), body.reason
            )
        )

    @router.get("/fonds/{fonds_id}/documents")
    def documents(
        fonds_id: UUID,
        request: Request,
        limit: int = Query(default=20, ge=1, le=100),
        offset: int = Query(default=0, ge=0, le=1000000),
        state: str = Query(default="", max_length=24),
    ) -> list[Record]:
        return invoke(
            lambda: service.documents(session_token(request), fonds_id, limit, offset, state)
        )

    @router.get("/documents/{document_id}")
    def detail(document_id: UUID, request: Request) -> Record:
        return invoke(lambda: service.detail(session_token(request), document_id))

    @router.get("/documents/{document_id}/results/{job_id}")
    def result(document_id: UUID, job_id: UUID, request: Request) -> Record:
        return invoke(lambda: service.result(session_token(request), document_id, job_id))

    @router.get("/fonds/{fonds_id}/failures")
    def failures(
        fonds_id: UUID,
        request: Request,
        limit: int = Query(default=20, ge=1, le=100),
        offset: int = Query(default=0, ge=0, le=1000000),
    ) -> list[Record]:
        return invoke(lambda: service.failures(session_token(request), fonds_id, limit, offset))

    @router.post("/failures/{failure_id}/{command}")
    def failure_action(
        failure_id: UUID, command: str, body: ReasonInput, request: Request
    ) -> Record:
        csrf = csrf_token(request, identity, settings)
        return invoke(
            lambda: service.command_failure(
                session_token(request), csrf, failure_id, command, body.reason
            )
        )

    return router
