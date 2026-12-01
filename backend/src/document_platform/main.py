"""Application factory; importing this module does not read secrets or connect."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from document_platform.api.health import health_router
from document_platform.api.identity import cookie_names, identity_router
from document_platform.api.ingestion import ingestion_router
from document_platform.api.processing import processing_router
from document_platform.api.security import RequireHTTPS
from document_platform.api.sources import sources_router
from document_platform.api.web import WebSecurityHeaders, attach_web
from document_platform.application.identity.service import IdentityService
from document_platform.application.readiness import ReadinessService
from document_platform.config import Settings
from document_platform.domain.identity.models import IdentityError
from document_platform.identity_runtime import build_identity_service
from document_platform.infrastructure.tls import api_ssl_context
from document_platform.ingestion_runtime import build_ingestion_service
from document_platform.processing_runtime import build_processing_service
from document_platform.source_runtime import build_source_service


def create_app(
    settings: Settings | None = None,
    readiness: ReadinessService | None = None,
    identity: IdentityService | None = None,
) -> FastAPI:
    """Validate API TLS and build the ASGI app without contacting dependencies."""
    settings = settings or Settings()
    api_ssl_context(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            await run_in_threadpool(app.state.source_service.close)

    app = FastAPI(
        lifespan=lifespan,
        title="Document platform",
        version="0.1.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        debug=False,
    )
    identity = identity or build_identity_service(settings)
    app.state.identity_service = identity
    session_cookie, csrf_cookie = cookie_names(settings)
    app.state.session_cookie_name = session_cookie

    @app.exception_handler(IdentityError)
    async def identity_error(request: Request, error: IdentityError) -> JSONResponse:
        response = JSONResponse(
            {"detail": str(error)}, status_code=error.status, headers={"Cache-Control": "no-store"}
        )
        if error.status == 401:
            for name in (session_cookie, csrf_cookie):
                response.delete_cookie(
                    name, path="/", secure=True, httponly=True, samesite="strict"
                )
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, error: RequestValidationError) -> JSONResponse:
        try:
            await run_in_threadpool(
                app.state.identity_service.audit_rejection, "security.validation"
            )
        except Exception:
            return JSONResponse(
                {"detail": "Identity service unavailable"},
                status_code=503,
                headers={"Cache-Control": "no-store"},
            )
        return JSONResponse(
            {"detail": "Invalid request"}, status_code=422, headers={"Cache-Control": "no-store"}
        )

    app.include_router(identity_router(identity, settings))
    app.include_router(
        ingestion_router(build_ingestion_service(settings, identity), identity, settings)
    )
    app.include_router(
        processing_router(build_processing_service(settings, identity), identity, settings)
    )
    source_service = build_source_service(settings, identity)
    app.state.source_service = source_service
    app.include_router(sources_router(source_service, identity, settings))
    app.add_middleware(RequireHTTPS)
    app.add_middleware(WebSecurityHeaders)
    attach_web(app, settings)
    app.include_router(health_router(readiness or ReadinessService.from_settings(settings)))
    return app
