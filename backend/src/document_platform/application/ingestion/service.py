"""Authorized intake commands: action, resource scope, state and audit commit together."""

from collections.abc import Callable
from datetime import UTC, datetime
from uuid import UUID, uuid4

from document_platform.application.identity.service import IdentityService
from document_platform.application.ingestion.ports import Repository, Storage, UnitOfWork
from document_platform.domain.identity.models import (
    Audit,
    ConflictError,
    IdentityError,
    PermissionDenied,
    User,
)
from document_platform.domain.ingestion.models import (
    ACTIVE_BATCHES,
    CODE,
    IntakeFault,
    Record,
    administrative_text,
    reason_text,
)

MONITOR = frozenset(
    {"documents.read", "failed.read", "processing.start", "processing.pause", "processing.stop"}
)


class IngestionService:
    def __init__(
        self, uow: UnitOfWork, identity: IdentityService, storage: Storage, batch_limit: int
    ) -> None:
        self.uow, self.identity, self.storage, self.batch_limit = (
            uow,
            identity,
            storage,
            batch_limit,
        )

    def _run(
        self,
        token: str,
        action: str,
        operation: Callable[[Repository, User, Record | None], Record | list[Record]],
        *,
        csrf: str | None = None,
        permission: str | None = None,
        admin: bool = False,
        fonds_id: UUID | None = None,
        batch_id: UUID | None = None,
        series_id: UUID | None = None,
        document_id: UUID | None = None,
        reason: str | None = None,
        resource_id: UUID | None = None,
    ) -> Record | list[Record]:
        error: IdentityError | None = None
        actor: User | None = None
        scope: UUID | None = None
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
                        repo.batch(batch_id)
                        if batch_id
                        else repo.fonds(fonds_id)
                        if fonds_id
                        else repo.catalog_series(series_id)
                        if series_id
                        else repo.document_identity(document_id)
                        if document_id
                        else None
                    )
                    if (batch_id or fonds_id or series_id or document_id) and context is None:
                        raise PermissionDenied("Resource unavailable")
                    if context:
                        scope = (
                            context["fonds_id"]
                            if batch_id or series_id or document_id
                            else context["id"]
                        )
                        if not repo.has_access(actor, scope):
                            raise PermissionDenied("Resource unavailable")
                    if reason is not None and not 3 <= len(reason.strip()) <= 500:
                        raise IdentityError("A reason of 3 to 500 characters is required")
                    result = operation(repo, actor, context)
                    if action == "fonds.create":
                        assert isinstance(result, dict)
                        scope = result["id"]
                    elif action == "series.create":
                        assert isinstance(result, dict)
                        resource_id = result["id"]
            except IdentityError as exc:
                error = exc
            except IntakeFault as exc:
                error = IdentityError(reason_text(str(exc)))
            repo.audit(
                Audit(
                    uuid4(),
                    actor.id if actor else None,
                    action,
                    resource_id or batch_id or series_id or document_id or scope,
                    "denied" if error else "ok",
                    datetime.now(UTC),
                    "Request denied" if error else reason,
                    fonds_id=scope,
                )
            )
        if error:
            raise error
        return result

    @staticmethod
    def _monitor(user: User) -> None:
        if not user.is_superuser and not user.permissions & MONITOR:
            raise PermissionDenied("Permission denied")

    @staticmethod
    def _page(limit: int, offset: int) -> None:
        if not 1 <= limit <= 100 or not 0 <= offset <= 1000000:
            raise IdentityError("Invalid pagination")

    def fonds(self, token: str) -> list[Record]:
        def operation(repo: Repository, actor: User, ctx: Record | None) -> list[Record]:
            self._monitor(actor)
            rows = repo.list_fonds(actor)
            for row in rows:
                row["incoming_path"] = (
                    str(self.storage.root / row["storage_key"] / "incoming")
                    if actor.is_superuser or "processing.start" in actor.permissions
                    else None
                )
            return rows

        value = self._run(token, "fonds.list", operation)
        assert isinstance(value, list)
        return value

    def create_fonds(self, token: str, csrf: str, name: str, key: str) -> Record:
        def operation(repo: Repository, actor: User, ctx: Record | None) -> Record:
            if (
                not 1 <= len(name.strip()) <= 100
                or not name.isprintable()
                or CODE.fullmatch(key) is None
                or key != key.upper()
            ):
                raise IdentityError("Invalid fonds name or storage key")
            row = repo.create_fonds(name.strip(), key)
            self.storage.ensure(key)
            return row

        value = self._run(token, "fonds.create", operation, csrf=csrf, admin=True)
        assert isinstance(value, dict)
        return value

    def members(self, token: str, fonds_id: UUID) -> list[Record]:
        value = self._run(
            token,
            "fonds.members",
            lambda r, a, c: r.memberships(fonds_id),
            admin=True,
            fonds_id=fonds_id,
        )
        assert isinstance(value, list)
        return value

    def grant(
        self, token: str, csrf: str, fonds_id: UUID, user_id: UUID, enabled: bool, reason: str
    ) -> Record:
        def operation(repo: Repository, actor: User, ctx: Record | None) -> Record:
            user = repo.user_by_id(user_id)
            if user is None:
                raise IdentityError("Account unavailable")
            repo.grant(fonds_id, user_id, enabled)
            return {"user_id": user_id, "enabled": enabled}

        value = self._run(
            token,
            "fonds.grant" if enabled else "fonds.revoke",
            operation,
            csrf=csrf,
            admin=True,
            fonds_id=fonds_id,
            reason=reason,
            resource_id=user_id,
        )
        assert isinstance(value, dict)
        return value

    def start(self, token: str, csrf: str, fonds_id: UUID) -> Record:
        def operation(repo: Repository, actor: User, ctx: Record | None) -> Record:
            assert ctx is not None
            if not ctx["active"]:
                raise ConflictError("Fonds is inactive")
            candidates = self.storage.candidates(ctx["storage_key"], self.batch_limit)
            if not candidates:
                raise ConflictError("There are no complete PDF files in this inbox")
            result = repo.start(fonds_id, actor.id, candidates)
            repo.event(fonds_id, result["id"], None, actor.id, "batch.started")
            return result

        value = self._run(
            token,
            "batch.start",
            operation,
            csrf=csrf,
            permission="processing.start",
            fonds_id=fonds_id,
        )
        assert isinstance(value, dict)
        return value

    def batches(self, token: str, fonds_id: UUID, limit: int, offset: int) -> list[Record]:
        self._page(limit, offset)

        def operation(repo: Repository, actor: User, ctx: Record | None) -> list[Record]:
            self._monitor(actor)
            return repo.batches(fonds_id, limit, offset)

        value = self._run(token, "batch.list", operation, fonds_id=fonds_id)
        assert isinstance(value, list)
        return value

    def detail(self, token: str, batch_id: UUID) -> Record:
        def operation(repo: Repository, actor: User, ctx: Record | None) -> Record:
            self._monitor(actor)
            assert ctx is not None
            return ctx

        value = self._run(token, "batch.detail", operation, batch_id=batch_id)
        assert isinstance(value, dict)
        return value

    def command(self, token: str, csrf: str, batch_id: UUID, command: str, reason: str) -> Record:
        permission = {
            "pause": "processing.pause",
            "resume": "processing.start",
            "stop": "processing.stop",
            "retry-publication": "processing.start",
        }.get(command)
        if permission is None:
            raise IdentityError("Invalid batch command")

        def operation(repo: Repository, actor: User, ctx: Record | None) -> Record:
            assert ctx is not None
            state = ctx["state"]
            if command == "retry-publication":
                repo.retry_outbox(batch_id)
                result = ctx
            else:
                if command == "pause" and state == "running":
                    state = "pause_requested"
                elif command == "stop" and state in ACTIVE_BATCHES:
                    state = "stop_requested"
                elif command == "resume" and state == "paused":
                    state = "running"
                else:
                    raise ConflictError("This batch command is not valid in the current state")
                result = repo.command_batch(
                    batch_id, state, actor.id if command == "resume" else None
                )
            repo.event(ctx["fonds_id"], batch_id, None, actor.id, "batch." + command)
            return result

        value = self._run(
            token,
            "batch." + command,
            operation,
            csrf=csrf,
            permission=permission,
            batch_id=batch_id,
            reason=reason,
        )
        assert isinstance(value, dict)
        return value

    def items(
        self, token: str, batch_id: UUID, limit: int, offset: int, search: str, state: str
    ) -> list[Record]:
        self._page(limit, offset)
        if len(search) > 100 or state not in {
            "",
            "pending",
            "claimed",
            "validating",
            "finishing",
            "admitted",
            "skipped",
            "failed",
            "pending_publish",
            "queued",
            "running",
            "waiting",
            "finalizing",
            "succeeded",
            "blocked",
        }:
            raise IdentityError("Invalid filter")

        def operation(repo: Repository, actor: User, ctx: Record | None) -> list[Record]:
            effective = state
            if not actor.is_superuser and "documents.read" not in actor.permissions:
                if "failed.read" not in actor.permissions:
                    raise PermissionDenied("Permission denied")
                effective = "failed"
            rows = repo.items(batch_id, limit, offset, search, effective)
            for row in rows:
                row["reason_text"] = reason_text(row["reason"])
            return rows

        value = self._run(token, "intake.list", operation, batch_id=batch_id)
        assert isinstance(value, list)
        return value

    def events(self, token: str, batch_id: UUID, limit: int, offset: int) -> list[Record]:
        self._page(limit, offset)
        value = self._run(
            token,
            "intake.events",
            lambda r, a, c: r.events(batch_id, limit, offset),
            permission="audit.read",
            batch_id=batch_id,
        )
        assert isinstance(value, list)
        return value

    def series(self, token: str, fonds_id: UUID, limit: int = 20, offset: int = 0) -> list[Record]:
        """List current series, including inactive entries, within the authorized fonds."""
        self._page(limit, offset)
        value = self._run(
            token,
            "series.list",
            lambda r, a, c: r.series(fonds_id, limit, offset),
            permission="documents.read",
            fonds_id=fonds_id,
        )
        assert isinstance(value, list)
        return value

    def create_series(
        self, token: str, csrf: str, fonds_id: UUID, name: str, reason: str
    ) -> Record:
        def operation(repo: Repository, actor: User, ctx: Record | None) -> Record:
            assert ctx is not None
            administrative_text(name, 200)
            administrative_text(reason, 500)
            if not ctx["active"]:
                raise ConflictError("Fonds is inactive")
            return repo.create_series(fonds_id, name, actor.id, reason)

        value = self._run(
            token,
            "series.create",
            operation,
            csrf=csrf,
            admin=True,
            permission="series.manage",
            fonds_id=fonds_id,
            reason=reason,
        )
        assert isinstance(value, dict)
        return value

    @staticmethod
    def _expected_revision(value: int) -> None:
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise IdentityError("Invalid expected revision")

    def revise_series(
        self,
        token: str,
        csrf: str,
        series_id: UUID,
        expected_revision: int,
        name: str,
        active: bool,
        reason: str,
    ) -> Record:
        """Append a catalog snapshot, serializing deactivation with context assignments."""

        def operation(repo: Repository, actor: User, ctx: Record | None) -> Record:
            assert ctx is not None
            self._expected_revision(expected_revision)
            administrative_text(name, 200)
            administrative_text(reason, 500)
            if not isinstance(active, bool):
                raise IdentityError("Invalid activity flag")
            if ctx["revision"] != expected_revision:
                raise ConflictError("The series changed; reload its current revision")
            return repo.append_series_revision(
                series_id,
                ctx["fonds_id"],
                expected_revision + 1,
                name,
                active,
                actor.id,
                reason,
            )

        value = self._run(
            token,
            "series.revise",
            operation,
            csrf=csrf,
            admin=True,
            permission="series.manage",
            series_id=series_id,
            reason=reason,
        )
        assert isinstance(value, dict)
        return value

    def series_revisions(
        self,
        token: str,
        series_id: UUID,
        limit: int = 20,
        offset: int = 0,
    ) -> list[Record]:
        self._page(limit, offset)
        value = self._run(
            token,
            "series.history",
            lambda r, a, c: r.series_revisions(series_id, limit, offset),
            permission="documents.read",
            series_id=series_id,
        )
        assert isinstance(value, list)
        return value

    @staticmethod
    def _empty_context(document: Record) -> Record:
        return {
            "document_id": document["id"],
            "fonds_id": document["fonds_id"],
            "revision": 0,
            **dict.fromkeys(
                (
                    "series_id",
                    "series_revision",
                    "series_name",
                    "series_current_name",
                    "series_active",
                    "box_number",
                    "folder_number",
                    "folder_name",
                    "document_number",
                    "actor_id",
                    "created_at",
                    "reason",
                )
            ),
        }

    def context(self, token: str, document_id: UUID) -> Record:
        """Return current supplied administrative context; historical absence is revision zero."""

        def operation(repo: Repository, actor: User, ctx: Record | None) -> Record:
            assert ctx is not None
            return repo.current_context(document_id) or self._empty_context(ctx)

        value = self._run(
            token,
            "documents.context.read",
            operation,
            permission="documents.read",
            document_id=document_id,
        )
        assert isinstance(value, dict)
        return value

    def context_revisions(
        self,
        token: str,
        document_id: UUID,
        limit: int = 20,
        offset: int = 0,
    ) -> list[Record]:
        self._page(limit, offset)
        value = self._run(
            token,
            "documents.context.history",
            lambda r, a, c: r.context_revisions(document_id, limit, offset),
            permission="documents.read",
            document_id=document_id,
        )
        assert isinstance(value, list)
        return value

    def update_context(
        self,
        token: str,
        csrf: str,
        document_id: UUID,
        expected_revision: int,
        values: Record,
        reason: str,
    ) -> Record:
        """Append a complete snapshot without changing document identity, bytes or AI work."""

        def operation(repo: Repository, actor: User, ctx: Record | None) -> Record:
            assert ctx is not None
            self._expected_revision(expected_revision)
            administrative_text(reason, 500)
            fields = {"box_number", "folder_number", "folder_name", "document_number"}
            if set(values) != fields | {"series_id"}:
                raise IdentityError("A complete administrative snapshot is required")
            for field in fields:
                administrative_text(
                    values[field], 255 if field == "folder_name" else 100, optional=True
                )
            selected = values["series_id"]
            if selected is not None and not isinstance(selected, UUID):
                raise IdentityError("Invalid series")
            previous = repo.current_context(document_id) or self._empty_context(ctx)
            if previous["revision"] != expected_revision:
                raise ConflictError("The context changed; reload its current revision")
            observed_revision = None
            if selected is not None:
                series = repo.catalog_series(selected)
                if series is None or series["fonds_id"] != ctx["fonds_id"]:
                    raise PermissionDenied("Resource unavailable")
                if not series["active"] and previous["series_id"] != selected:
                    raise ConflictError("The series is inactive")
                observed_revision = series["revision"]
            return repo.append_context_revision(
                document_id,
                ctx["fonds_id"],
                expected_revision + 1,
                values,
                observed_revision,
                actor.id,
                reason,
            )

        value = self._run(
            token,
            "documents.context.update",
            operation,
            csrf=csrf,
            admin=True,
            permission="documents.context.update",
            document_id=document_id,
            reason=reason,
        )
        assert isinstance(value, dict)
        return value
