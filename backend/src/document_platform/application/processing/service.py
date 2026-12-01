"""Authorized processing queries and commands; controller-independent transactions."""

from collections.abc import Callable
from datetime import UTC, datetime
from uuid import UUID, uuid4

from pydantic import ValidationError

from document_platform.application.identity.service import IdentityService
from document_platform.application.processing.ports import Repository, UnitOfWork
from document_platform.config import Settings
from document_platform.domain.identity.models import Audit, IdentityError, PermissionDenied, User
from document_platform.domain.processing.models import (
    ProcessingFault,
    Record,
    profile_for_new_version,
)

Operation = Callable[[Repository, User, Record | None], Record | list[Record]]


class ProcessingService:
    def __init__(self, uow: UnitOfWork, identity: IdentityService, settings: Settings) -> None:
        self.uow, self.identity, self.settings = uow, identity, settings

    def _run(
        self,
        token: str,
        action: str,
        operation: Operation,
        *,
        csrf: str | None = None,
        permission: str | None = None,
        admin: bool = False,
        fonds_id: UUID | None = None,
        document_id: UUID | None = None,
        failure_id: UUID | None = None,
        reason: str | None = None,
    ) -> Record | list[Record]:
        actor: User | None = None
        scope: UUID | None = None
        error: IdentityError | None = None
        result: Record | list[Record]
        with self.uow() as repo:
            repo.lock_security_state()
            try:
                with repo.atomic():
                    actor = self.identity.authorize(
                        repo,
                        token,
                        csrf=csrf,
                        mutation=csrf is not None,
                        permission=permission,
                        admin=admin,
                    )
                    context = (
                        repo.fonds(fonds_id)
                        if fonds_id
                        else repo.document(document_id)
                        if document_id
                        else repo.failure(failure_id)
                        if failure_id
                        else None
                    )
                    if fonds_id or document_id or failure_id:
                        if context is None:
                            raise PermissionDenied("Resource unavailable")
                        scope = context["id"] if fonds_id else context["fonds_id"]
                        if not repo.has_access(actor, scope):
                            raise PermissionDenied("Resource unavailable")
                    if reason is not None and (
                        not 3 <= len(reason.strip()) <= 500 or not reason.isprintable()
                    ):
                        raise IdentityError("A reason of 3 to 500 printable characters is required")
                    result = operation(repo, actor, context)
            except IdentityError as exc:
                error = exc
            except (ValidationError, ProcessingFault):
                error = IdentityError("Invalid metadata profile or operation")
            audit_resource = failure_id or document_id or scope
            if error is None and action == "profile.created" and isinstance(result, dict):
                audit_resource = result["id"]
            repo.audit(
                Audit(
                    uuid4(),
                    actor.id if actor else None,
                    action,
                    audit_resource,
                    "denied" if error else "ok",
                    datetime.now(UTC),
                    "Request denied" if error else reason,
                    fonds_id=scope,
                )
            )
        if error:
            raise error
        return result

    def template(self, token: str) -> Record:
        from document_platform.domain.processing.defaults import initial_profile

        value = self._run(
            token, "profile.template", lambda r, a, c: initial_profile().model_dump(), admin=True
        )
        assert isinstance(value, dict)
        return value

    def overview(self, token: str) -> Record:
        def operation(repo: Repository, actor: User, context: Record | None) -> Record:
            if not actor.is_superuser and not actor.permissions & {
                "documents.read",
                "documents.content.read",
                "failed.read",
            }:
                raise PermissionDenied("Permission denied")
            return {
                "fonds": repo.list_fonds(actor),
                "model": self.settings.ai_model,
                "enabled": self.settings.ai_enabled,
                "worker_deferred": self.settings.deployment != "pilot",
                "payment_approval_required": self.settings.deployment == "pilot",
                "key_configured": bool(self.settings.ai_api_key) if actor.is_superuser else None,
            }

        value = self._run(token, "processing.overview", operation)
        assert isinstance(value, dict)
        return value

    @staticmethod
    def _page(limit: int, offset: int) -> None:
        if not 1 <= limit <= 100 or not 0 <= offset <= 1000000:
            raise IdentityError("Invalid pagination")

    def profiles(self, token: str, fonds_id: UUID) -> list[Record]:
        value = self._run(
            token,
            "profile.list",
            lambda r, a, c: r.profiles(fonds_id),
            admin=True,
            fonds_id=fonds_id,
        )
        assert isinstance(value, list)
        return value

    def save_profile(
        self,
        token: str,
        csrf: str,
        fonds_id: UUID,
        definition: Record,
        reason: str,
    ) -> Record:
        value = self._run(
            token,
            "profile.created",
            lambda repo, actor, ctx: repo.save_profile(
                fonds_id, actor.id, profile_for_new_version(definition)
            ),
            csrf=csrf,
            admin=True,
            fonds_id=fonds_id,
            reason=reason,
        )
        assert isinstance(value, dict)
        return value

    def documents(
        self, token: str, fonds_id: UUID, limit: int, offset: int, state: str
    ) -> list[Record]:
        self._page(limit, offset)
        if state not in {
            "",
            "queued",
            "pending_publish",
            "pending",
            "running",
            "waiting",
            "finalizing",
            "succeeded",
            "failed",
            "blocked",
        }:
            raise IdentityError("Invalid state")
        value = self._run(
            token,
            "processing.documents",
            lambda r, a, c: r.documents(fonds_id, limit, offset, state),
            permission="documents.read",
            fonds_id=fonds_id,
        )
        assert isinstance(value, list)
        return value

    def detail(self, token: str, document_id: UUID) -> Record:
        def operation(repo: Repository, actor: User, context: Record | None) -> Record:
            assert context is not None
            return {
                "id": context["id"],
                "code": context["code"],
                "pages": context["pages"],
                "attempts": repo.executions(document_id),
                "can_read_content": actor.is_superuser
                or "documents.content.read" in actor.permissions,
            }

        value = self._run(
            token,
            "processing.detail",
            operation,
            permission="documents.read",
            document_id=document_id,
        )
        assert isinstance(value, dict)
        return value

    def result(self, token: str, document_id: UUID, job_id: UUID) -> Record:
        def operation(repo: Repository, actor: User, context: Record | None) -> Record:
            if not any(row["job_id"] == job_id for row in repo.executions(document_id)):
                raise PermissionDenied("Resource unavailable")
            row = repo.result(job_id)
            execution = repo.execution(job_id)
            labels = (
                {}
                if not execution or not execution["definition"]
                else {f["key"]: f["label"] for f in execution["definition"]["fields"]}
            )
            return {"result": row["payload"] if row else None, "labels": labels}

        value = self._run(
            token,
            "processing.result",
            operation,
            permission="documents.content.read",
            document_id=document_id,
        )
        assert isinstance(value, dict)
        return value

    def failures(self, token: str, fonds_id: UUID, limit: int, offset: int) -> list[Record]:
        self._page(limit, offset)

        def operation(repo: Repository, actor: User, context: Record | None) -> list[Record]:
            repo.register_admission_failures(fonds_id)
            return repo.list_failures(fonds_id, limit, offset)

        value = self._run(
            token, "failure.list", operation, permission="failed.read", fonds_id=fonds_id
        )
        assert isinstance(value, list)
        return value

    def command_failure(
        self,
        token: str,
        csrf: str,
        failure_id: UUID,
        command: str,
        reason: str,
    ) -> Record:
        if command not in {"retry", "dismiss"}:
            raise IdentityError("Invalid failure action")

        def operation(repo: Repository, actor: User, context: Record | None) -> Record:
            assert context is not None
            if command == "dismiss":
                repo.dismiss(failure_id, actor.id, reason.strip())
                return {"id": failure_id, "state": "dismissed"}
            if (
                context["stage"] == "admission"
                and not actor.is_superuser
                and ("processing.start" not in actor.permissions)
            ):
                raise PermissionDenied("Admission retry also requires processing.start")
            return repo.retry(context, actor.id, reason.strip(), self.settings.ai_model)

        value = self._run(
            token,
            "failure." + command,
            operation,
            csrf=csrf,
            permission="failed." + command,
            failure_id=failure_id,
            reason=reason.strip(),
        )
        assert isinstance(value, dict)
        return value
