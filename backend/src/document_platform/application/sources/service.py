"""Authorized metadata exploration; no admission or provider operations."""

import contextlib
import json
import os
import secrets
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from document_platform.application.identity.service import IdentityService
from document_platform.application.sources.ports import Repository, Storage, UnitOfWork
from document_platform.config import Settings
from document_platform.domain.identity.models import (
    Audit,
    ConflictError,
    IdentityError,
    PermissionDenied,
    User,
    digest,
)
from document_platform.domain.ingestion.models import IntakeFault, Record, document_code
from document_platform.domain.sources.models import Binding, SourceFault, validate_components

ACTIVE = {"ready", "scanning", "paused"}
SOURCE_FIELDS = ("id", "label", "binding_ref", "binding_revision", "revision", "active")
SCOPE_FIELDS = ("id", "source_id", "fonds_id", "label", "revision", "active", "code_convention")


def encoded(value: object) -> int:
    return len(
        json.dumps(
            value, ensure_ascii=False, separators=(",", ":"), sort_keys=True, default=str
        ).encode("utf-8")
    )


def text(value: str, maximum: int, minimum: int = 1) -> str:
    if not value.isprintable() or not minimum <= len(value.strip()) <= maximum:
        raise IdentityError("Invalid administrative text")
    return value.strip()


def close_stream(stream: Iterator[Record]) -> None:
    close = getattr(stream, "close", None)
    if close:
        with contextlib.suppress(ValueError):
            close()


@dataclass
class Traversal:
    actor: UUID
    session: str
    scope: UUID
    source: UUID
    source_revision: int
    scope_revision: int
    binding: Binding
    path: list[str]
    stream: Iterator[Record]
    deadline: datetime
    cursor: str
    limit: int = 0
    busy: bool = False
    timer: threading.Timer | None = None
    incomplete: bool = False
    cause: str | None = None


class SourceService:
    """One API process holds cursors; SQL retains observations after interruption."""

    def __init__(
        self,
        uow: UnitOfWork,
        identity: IdentityService,
        storage: Storage,
        settings: Settings,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.uow, self.identity, self.storage, self.settings = uow, identity, storage, settings
        self.clock = clock or (lambda: datetime.now(UTC))
        self.instance_id = uuid4()
        self.lock = threading.RLock()
        self.executions: dict[UUID, Traversal] = {}
        self.navigation: dict[str, Traversal] = {}
        self.readers: dict[str, tuple[UUID, str, UUID, int, int, datetime]] = {}
        self.replays: dict[str, tuple[UUID, str, UUID, datetime, Record]] = {}

    def _ttl(self) -> datetime:
        return self.clock() + timedelta(seconds=self.settings.source_cursor_seconds)

    def _drop(self, key: UUID | str, navigation: bool = False) -> None:
        with self.lock:
            item = (
                self.navigation.pop(str(key), None)
                if navigation
                else self.executions.pop(UUID(str(key)), None)
            )
        if item:
            if item.timer:
                item.timer.cancel()
            close_stream(item.stream)

    def _arm(self, key: UUID | str, item: Traversal, navigation: bool = False) -> None:
        if item.timer:
            item.timer.cancel()
        item.timer = threading.Timer(
            max(0.01, (item.deadline - self.clock()).total_seconds()),
            self._drop,
            args=(key, navigation),
        )
        item.timer.daemon = True
        item.timer.start()

    def close(self) -> None:
        for key in list(self.executions):
            self._drop(key)
        for nav_key in list(self.navigation):
            self._drop(nav_key, True)
        with self.lock:
            self.readers.clear()
            self.replays.clear()

    def _prune(self) -> None:
        now = self.clock()
        with self.lock:
            expired = [k for k, v in self.executions.items() if v.deadline <= now]
            nav = [k for k, v in self.navigation.items() if v.deadline <= now]
            self.readers = {k: v for k, v in self.readers.items() if v[-1] > now}
            self.replays = {k: v for k, v in self.replays.items() if v[-2] > now}
        for key in expired:
            self._drop(key)
        for nav_key in nav:
            self._drop(nav_key, True)

    def _invalidate(self, scope: UUID | None = None, source: UUID | None = None) -> None:
        with self.lock:
            previews = [
                k for k, v in self.executions.items() if v.scope == scope or v.source == source
            ]
            nav = [k for k, v in self.navigation.items() if v.scope == scope or v.source == source]
        for key in previews:
            self._drop(key)
        for nav_key in nav:
            self._drop(nav_key, True)

    def _run(
        self,
        token: str,
        action: str,
        operation: Callable[[Repository, User, Record | None], Record | list[Record]],
        *,
        csrf: str | None = None,
        manage: bool = False,
        fonds: UUID | None = None,
        source: UUID | None = None,
        scope: UUID | None = None,
        preview: UUID | None = None,
        recover: bool = False,
    ) -> Record | list[Record]:
        error: IdentityError | None = None
        actor: User | None = None
        fonds_id: UUID | None = None
        result: Record | list[Record] = {}
        with self.uow() as repo:
            repo.lock_security_state()
            try:
                with repo.atomic():
                    actor = self.identity.authorize(
                        repo,
                        token,
                        csrf=csrf,
                        mutation=csrf is not None,
                        permission="sources.manage" if manage else "sources.explore",
                        admin=True,
                    )
                    if recover:
                        with self.lock:
                            repo.recover_previews(
                                self.instance_id, list(self.executions), self.clock()
                            )
                    ctx = (
                        repo.preview(preview)
                        if preview
                        else repo.scope(scope)
                        if scope
                        else repo.source(source)
                        if source
                        else repo.fonds(fonds)
                        if fonds
                        else None
                    )
                    if (preview or scope or source or fonds) and ctx is None:
                        raise PermissionDenied("Resource unavailable")
                    if ctx:
                        fonds_id = ctx.get("fonds_id") if scope or preview else fonds
                        if fonds_id and not repo.has_access(actor, fonds_id):
                            raise PermissionDenied("Resource unavailable")
                        if preview and ctx["actor_id"] != actor.id:
                            raise PermissionDenied("Resource unavailable")
                    result = operation(repo, actor, ctx)
            except IdentityError as exc:
                error = exc
            except (SourceFault, IntakeFault):
                error = IdentityError("Source operation unavailable")
            repo.audit(
                Audit(
                    uuid4(),
                    actor.id if actor else None,
                    action,
                    preview or scope or source or fonds,
                    "denied" if error else "ok",
                    self.clock(),
                    "Request denied" if error else "Source operation completed",
                    fonds_id=fonds_id,
                )
            )
        if error:
            if preview:
                with self.lock:
                    execution = self.executions.get(preview)
                    owned = execution is not None and execution.session == digest(token)
                if owned:
                    self._drop(preview)
            raise error
        return result

    @staticmethod
    def _page(limit: int, offset: int = 0) -> None:
        if not 1 <= limit <= 100 or not 0 <= offset <= 1000000:
            raise IdentityError("Invalid pagination")

    @staticmethod
    def _public(row: Record, fields: tuple[str, ...], detail: bool = False) -> Record:
        return {key: row[key] for key in fields + (("prefix_components",) if detail else ())}

    @staticmethod
    def _active(row: Record) -> None:
        if not row["active"] or not row["source_active"]:
            raise PermissionDenied("Resource unavailable")

    @staticmethod
    def _same(left: Record, right: Record) -> None:
        if any(
            left.get(k) != right.get(k)
            for k in (
                "revision",
                "source_revision",
                "binding_fingerprint",
                "prefix_components",
                "source_id",
                "fonds_id",
            )
        ):
            raise ConflictError("Source configuration changed")

    def _binding(self, row: Record, verify: bool = False) -> Binding:
        value = (self.storage.binding if verify else self.storage.configured)(row["binding_ref"])
        expected = row.get("current_binding_fingerprint", row["binding_fingerprint"])
        if value.fingerprint != expected or value.revision != row["binding_revision"]:
            raise ConflictError("Source configuration changed")
        return value

    def _preview_policy(self, row: Record) -> None:
        if not row["scope_active"] or not row["source_active"]:
            raise PermissionDenied("Resource unavailable")
        if (
            row["scope_revision"] != row["current_scope_revision"]
            or row["source_revision"] != row["current_source_revision"]
            or row["binding_fingerprint"] != row["current_binding_fingerprint"]
        ):
            raise ConflictError("Source configuration changed")
        if row["expires_at"] <= self.clock():
            raise PermissionDenied("Result expired")

    def _scope(
        self, token: str, scope: UUID, csrf: str | None = None, manage: bool = False
    ) -> Record:
        def op(repo: Repository, actor: User, ctx: Record | None) -> Record:
            assert ctx is not None
            self._active(ctx)
            return dict(ctx, request_actor=actor.id)

        row = self._run(token, "sources.scope.authorize", op, scope=scope, csrf=csrf, manage=manage)
        assert isinstance(row, dict)
        return row

    def _preview(self, token: str, preview: UUID, csrf: str | None = None) -> Record:
        def op(repo: Repository, actor: User, ctx: Record | None) -> Record:
            assert ctx is not None
            self._preview_policy(ctx)
            return ctx

        row = self._run(token, "sources.preview.read", op, preview=preview, csrf=csrf, recover=True)
        assert isinstance(row, dict)
        self._prune()
        try:
            self._binding(row)
        except (SourceFault, IdentityError):
            self._drop(preview)
            raise PermissionDenied("Resource unavailable") from None
        return row

    def bindings(self, token: str) -> list[Record]:
        self._run(token, "sources.bindings", lambda r, a, c: {}, manage=True)
        try:
            rows = self.storage.bindings()
            self._run(token, "sources.bindings.authorize", lambda r, a, c: {}, manage=True)
            return rows
        except SourceFault:
            raise IdentityError("Source configuration unavailable") from None

    def sources(self, token: str, limit: int = 20, offset: int = 0) -> list[Record]:
        self._page(limit, offset)
        rows = self._run(
            token, "sources.list", lambda r, a, c: r.sources(limit, offset), manage=True
        )
        assert isinstance(rows, list)
        return [self._public(row, SOURCE_FIELDS) for row in rows]

    def _configured(self, rows: list[Record]) -> dict[str, Binding]:
        result = {}
        for row in rows:
            with contextlib.suppress(SourceFault):
                result[row["binding_ref"]] = self.storage.configured(row["binding_ref"])
        return result

    @staticmethod
    def _overlap(repo: Repository, candidate: Record, bindings: dict[str, Binding]) -> None:
        def parts(binding: Binding, row: Record) -> tuple[str, ...]:
            values = tuple(binding.root.parts) + tuple(row["prefix_components"])
            return tuple(x.casefold() for x in values) if os.name == "nt" else values

        left = bindings.get(candidate["binding_ref"])
        if left is None:
            raise ConflictError("Source configuration unavailable")
        for other in repo.active_scopes():
            if other["id"] == candidate["id"] or other["fonds_id"] == candidate["fonds_id"]:
                continue
            right = bindings.get(other["binding_ref"])
            if right is None:
                raise ConflictError("Cannot verify existing source isolation")
            if left.ref != right.ref and left.dev == right.dev and left.ino != right.ino:
                raise ConflictError("Use one binding for isolated scopes on the same volume")
            a, b = parts(left, candidate), parts(right, other)
            if (left.dev, left.ino) == (right.dev, right.ino):
                a, b = tuple(candidate["prefix_components"]), tuple(other["prefix_components"])
                if os.name == "nt":
                    a, b = tuple(x.casefold() for x in a), tuple(x.casefold() for x in b)
            if a[: len(b)] == b or b[: len(a)] == a:
                raise ConflictError("Overlapping source scopes")

    def create_source(
        self, token: str, csrf: str, label: str, binding_ref: str, reason: str
    ) -> Record:
        self._run(token, "sources.create.authorize", lambda r, a, c: {}, csrf=csrf, manage=True)
        label, reason = text(label, 100), text(reason, 500, 3)
        binding = self.storage.binding(binding_ref)

        def op(repo: Repository, actor: User, ctx: Record | None) -> Record:
            row = repo.insert_source(
                dict(
                    id=uuid4(),
                    label=label,
                    binding_ref=binding.ref,
                    binding_revision=binding.revision,
                    binding_fingerprint=binding.fingerprint,
                    revision=1,
                    active=True,
                    actor_id=actor.id,
                )
            )
            repo.source_event(row, actor.id, "sources.create", reason)
            return self._public(row, SOURCE_FIELDS)

        result = self._run(token, "sources.create", op, csrf=csrf, manage=True)
        assert isinstance(result, dict)
        return result

    def revise_source(
        self,
        token: str,
        csrf: str,
        source: UUID,
        expected_revision: int,
        label: str,
        binding_ref: str,
        active: bool,
        reason: str,
    ) -> Record:
        original = self._run(
            token,
            "sources.revise.authorize",
            lambda r, a, c: c or {},
            source=source,
            csrf=csrf,
            manage=True,
        )
        assert isinstance(original, dict)
        label, reason = text(label, 100), text(reason, 500, 3)
        bindings: dict[str, Binding] = {}
        binding = self.storage.binding(binding_ref) if active else None
        if not active and binding_ref != original["binding_ref"]:
            raise IdentityError("Deactivation cannot rebind a source")
        if binding:
            if (
                binding.ref == original["binding_ref"]
                and binding.fingerprint != original["binding_fingerprint"]
                and binding.revision <= original["binding_revision"]
            ):
                raise ConflictError("Binding revision must advance")
            rows = self._run(
                token, "sources.isolation.snapshot", lambda r, a, c: r.active_scopes(), manage=True
            )
            assert isinstance(rows, list)
            bindings = self._configured(rows)
            bindings[binding.ref] = binding

        def op(repo: Repository, actor: User, ctx: Record | None) -> Record:
            assert ctx is not None
            if ctx["revision"] != expected_revision or original["revision"] != expected_revision:
                raise ConflictError("Stale source revision")
            row = dict(
                ctx, label=label, revision=ctx["revision"] + 1, active=active, actor_id=actor.id
            )
            if binding:
                row.update(
                    binding_ref=binding.ref,
                    binding_revision=binding.revision,
                    binding_fingerprint=binding.fingerprint,
                )
                for scoped in repo.source_active_scopes(source):
                    self._overlap(repo, dict(scoped, binding_ref=binding.ref), bindings)
            changed = repo.update_source(source, row)
            repo.source_event(changed, actor.id, "sources.revise", reason)
            return self._public(changed, SOURCE_FIELDS)

        result = self._run(token, "sources.revise", op, source=source, csrf=csrf, manage=True)
        self._invalidate(source=source)
        assert isinstance(result, dict)
        return result

    def events(self, token: str, source: UUID, limit: int = 20, offset: int = 0) -> list[Record]:
        self._page(limit, offset)
        rows = self._run(
            token,
            "sources.events",
            lambda r, a, c: r.source_events(source, limit, offset),
            source=source,
            manage=True,
        )
        assert isinstance(rows, list)
        return rows

    def scopes(
        self,
        token: str,
        fonds: UUID,
        limit: int = 20,
        offset: int = 0,
        include_inactive: bool = False,
    ) -> list[Record]:
        self._page(limit, offset)
        rows = self._run(
            token,
            "sources.scopes.list",
            lambda r, a, c: r.source_scopes(fonds, include_inactive, limit, offset),
            fonds=fonds,
            manage=include_inactive,
        )
        assert isinstance(rows, list)
        result = []
        for row in rows:
            if not include_inactive:
                try:
                    self._binding(row)
                except (SourceFault, IdentityError):
                    continue
            result.append(self._public(row, SCOPE_FIELDS))
        return result

    def scope_detail(self, token: str, scope: UUID) -> Record:
        row = self._run(
            token, "sources.scope.detail", lambda r, a, c: c or {}, scope=scope, manage=True
        )
        assert isinstance(row, dict)
        return self._public(row, SCOPE_FIELDS, True)

    @staticmethod
    def _convention(value: str) -> str:
        if value not in {"not_checked", "filename_v1"}:
            raise IdentityError("Invalid code convention")
        return value

    def _probe(self, binding: Binding, prefix: list[str]) -> None:
        stream = self.storage.walk(binding, prefix, [], False)
        try:
            first = next(stream, None)
            if (
                first
                and first["kind"] == "error"
                and first.get("reason") in {"source_unavailable", "source_changed", "access_denied"}
            ):
                raise SourceFault(first["reason"])
            self.storage.validate(binding)
        finally:
            close_stream(stream)

    def create_scope(
        self,
        token: str,
        csrf: str,
        fonds: UUID,
        source_id: UUID,
        label: str,
        prefix_components: object,
        code_convention: str,
        reason: str,
    ) -> Record:
        self._run(
            token,
            "sources.scope.create.authorize",
            lambda r, a, c: {},
            fonds=fonds,
            csrf=csrf,
            manage=True,
        )
        source = self._run(
            token,
            "sources.scope.source",
            lambda r, a, c: c or {},
            source=source_id,
            csrf=csrf,
            manage=True,
        )
        assert isinstance(source, dict)
        if not source["active"]:
            raise PermissionDenied("Resource unavailable")
        prefix = validate_components(prefix_components)
        label, reason = text(label, 100), text(reason, 500, 3)
        convention = self._convention(code_convention)
        binding = self._binding(source, True)
        self._probe(binding, prefix)
        rows = self._run(
            token, "sources.isolation.snapshot", lambda r, a, c: r.active_scopes(), manage=True
        )
        assert isinstance(rows, list)
        bindings = self._configured(rows)
        bindings[binding.ref] = binding

        def op(repo: Repository, actor: User, ctx: Record | None) -> Record:
            current = repo.source(source_id)
            if (
                current is None
                or not current["active"]
                or current["revision"] != source["revision"]
            ):
                raise ConflictError("Source configuration changed")
            row = dict(
                id=uuid4(),
                source_id=source_id,
                fonds_id=fonds,
                label=label,
                prefix_components=prefix,
                code_convention=convention,
                revision=1,
                active=True,
                actor_id=actor.id,
                binding_ref=binding.ref,
            )
            self._overlap(repo, row, bindings)
            created = repo.insert_scope(row)
            repo.source_event(created, actor.id, "sources.scope.create", reason, scope=True)
            return self._public(created, SCOPE_FIELDS, True)

        result = self._run(token, "sources.scope.create", op, fonds=fonds, csrf=csrf, manage=True)
        assert isinstance(result, dict)
        return result

    def revise_scope(
        self,
        token: str,
        csrf: str,
        scope: UUID,
        expected_revision: int,
        label: str,
        prefix_components: object,
        code_convention: str,
        active: bool,
        reason: str,
    ) -> Record:
        original = self._run(
            token,
            "sources.scope.revise.authorize",
            lambda r, a, c: c or {},
            scope=scope,
            csrf=csrf,
            manage=True,
        )
        assert isinstance(original, dict)
        prefix = validate_components(prefix_components)
        label, reason = text(label, 100), text(reason, 500, 3)
        convention = self._convention(code_convention)
        bindings: dict[str, Binding] = {}
        if active:
            if not original["source_active"]:
                raise PermissionDenied("Resource unavailable")
            binding = self._binding(original, True)
            self._probe(binding, prefix)
            rows = self._run(
                token, "sources.isolation.snapshot", lambda r, a, c: r.active_scopes(), manage=True
            )
            assert isinstance(rows, list)
            bindings = self._configured(rows)
            bindings[binding.ref] = binding

        def op(repo: Repository, actor: User, ctx: Record | None) -> Record:
            assert ctx is not None
            self._same(original, ctx)
            if ctx["revision"] != expected_revision:
                raise ConflictError("Stale scope revision")
            row = dict(
                ctx,
                label=label,
                prefix_components=prefix,
                code_convention=convention,
                active=active,
                revision=ctx["revision"] + 1,
                actor_id=actor.id,
            )
            if active:
                self._overlap(repo, row, bindings)
            changed = repo.update_scope(scope, row)
            repo.source_event(changed, actor.id, "sources.scope.revise", reason, scope=True)
            return self._public(changed, SCOPE_FIELDS, True)

        result = self._run(token, "sources.scope.revise", op, scope=scope, csrf=csrf, manage=True)
        self._invalidate(scope=scope)
        assert isinstance(result, dict)
        return result

    def directories(
        self,
        token: str,
        csrf: str,
        scope: UUID,
        path_components: object,
        cursor: str | None = None,
        limit: int = 20,
    ) -> Record:
        row = self._scope(token, scope, csrf)
        self._prune()
        self._page(limit)
        path = validate_components(path_components)
        session = digest(token)
        binding = self._binding(row, True)
        with self.lock:
            if cursor:
                item = self.navigation.get(cursor)
                if item is None or (
                    item.actor,
                    item.session,
                    item.scope,
                    item.path,
                    item.limit,
                ) != (row["request_actor"], session, scope, path, limit):
                    raise ConflictError("Navigation cursor unavailable")
                if (
                    item.source_revision != row["source_revision"]
                    or item.scope_revision != row["revision"]
                    or item.binding.fingerprint != binding.fingerprint
                ):
                    self._drop(cursor, True)
                    raise ConflictError("Source configuration changed")
                key = cursor
            else:
                own = [key for key, v in self.navigation.items() if v.actor == row["request_actor"]]
                if len(own) >= 2:
                    self._drop(own[0], True)
                if len(self.navigation) >= 4:
                    self._drop(next(iter(self.navigation)), True)
                key = secrets.token_urlsafe(32)
                item = Traversal(
                    row["request_actor"],
                    session,
                    scope,
                    row["source_id"],
                    row["source_revision"],
                    row["revision"],
                    binding,
                    path,
                    self.storage.walk(binding, row["prefix_components"], path, False),
                    self._ttl(),
                    key,
                    limit,
                )
                self.navigation[key] = item
            if item.busy:
                raise ConflictError("Navigation step busy")
            item.busy = True
        directories: list[Record] = []
        finished, partial, reason = False, item.incomplete, item.cause
        try:
            end = time.monotonic() + self.settings.source_step_seconds
            for _ in range(self.settings.source_step_entries):
                if time.monotonic() >= end or len(directories) >= limit:
                    break
                try:
                    entry = next(item.stream)
                except StopIteration:
                    finished = True
                    break
                if entry["kind"] == "directory":
                    directories.append(
                        {"name": entry["name"], "path_components": entry["path_components"]}
                    )
                elif entry["kind"] in {"excluded", "error"}:
                    partial, reason = True, entry.get("reason")
                    item.incomplete, item.cause = partial, reason
            self.storage.validate(binding)
            current = self._scope(token, scope, csrf)
            self._same(row, current)
            self._binding(current)
            with self.lock:
                if self.navigation.get(key) is not item:
                    raise ConflictError("Navigation cursor unavailable")
                item.busy = False
                if finished:
                    self._drop(key, True)
                    next_cursor = None
                else:
                    next_cursor = secrets.token_urlsafe(32)
                    self.navigation.pop(key)
                    self.navigation[next_cursor] = item
                    item.deadline, item.cursor = self._ttl(), next_cursor
                    self._arm(next_cursor, item, True)
            return dict(
                scope_id=scope,
                path_components=path,
                directories=directories,
                next_cursor=next_cursor,
                enumeration_complete=finished,
                partial=partial,
                reason=reason,
            )
        except (SourceFault, IdentityError):
            self._drop(key, True)
            close_stream(item.stream)
            raise IdentityError("Source navigation unavailable") from None

    @staticmethod
    def _counters(convention: str) -> Record:
        return dict(
            observed_entries=0,
            observations=0,
            pdf_named_entries=0,
            regular_pdf_candidates=0,
            known_size_bytes=0,
            unknown_size_count=0,
            excluded_entries=0,
            access_error_count=0,
            potential_duplicate_codes=None if convention == "not_checked" else 0,
            incomplete=False,
        )

    def _snapshot(self, row: Record) -> Record:
        counts = row["counters"]
        with self.lock:
            execution = self.executions.get(row["id"])
            cursor = execution.cursor if execution and row["state"] in ACTIVE else None
        result = {
            key: row[key]
            for key in (
                "id",
                "scope_id",
                "source_id",
                "fonds_id",
                "path_components",
                "series_id",
                "state",
                "scan_finished",
                "coverage",
                "created_at",
                "expires_at",
            )
        }
        result.update(
            {
                key: counts[key]
                for key in (
                    "pdf_named_entries",
                    "regular_pdf_candidates",
                    "known_size_bytes",
                    "unknown_size_count",
                    "excluded_entries",
                    "access_error_count",
                    "potential_duplicate_codes",
                )
            }
        )
        result.update(
            code_check=row["code_convention"],
            content_hashes_checked=False,
            pdf_structure_checked=False,
            stop_reason=row["reason"],
            next_cursor=cursor,
        )
        return result

    def create_preview(
        self,
        token: str,
        csrf: str,
        scope: UUID,
        path_components: object,
        series_id: UUID | None = None,
    ) -> Record:
        original = self._scope(token, scope, csrf)
        self._prune()
        path = validate_components(path_components)
        binding = self._binding(original, True)
        session, preview_id, now = digest(token), uuid4(), self.clock()
        item = Traversal(
            original["request_actor"],
            session,
            scope,
            original["source_id"],
            original["source_revision"],
            original["revision"],
            binding,
            path,
            self.storage.walk(binding, original["prefix_components"], path, True),
            self._ttl(),
            secrets.token_urlsafe(32),
        )
        counts = self._counters(original["code_convention"])
        selection = encoded(dict(scope_id=scope, path_components=path, series_id=series_id))
        metadata = selection + encoded(counts)

        def op(repo: Repository, actor: User, ctx: Record | None) -> Record:
            assert ctx is not None
            self._active(ctx)
            self._same(original, ctx)
            if series_id:
                series = repo.catalog_series(series_id)
                if series is None or series["fonds_id"] != ctx["fonds_id"] or not series["active"]:
                    raise PermissionDenied("Resource unavailable")
            if (
                repo.active_preview_count(actor.id)
                or repo.active_preview_count() >= self.settings.source_max_active
            ):
                raise ConflictError("Active exploration limit reached")
            if (
                metadata + 128 > self.settings.source_preview_bytes
                or repo.total_metadata_bytes() + metadata + 128 > self.settings.source_total_bytes
            ):
                raise ConflictError("Metadata quota exhausted")
            row = dict(
                id=preview_id,
                actor_id=actor.id,
                scope_id=scope,
                fonds_id=ctx["fonds_id"],
                source_revision=ctx["source_revision"],
                scope_revision=ctx["revision"],
                binding_fingerprint=binding.fingerprint,
                session_hash=session,
                instance_id=self.instance_id,
                path_components=path,
                series_id=series_id,
                created_at=now,
                expires_at=now + timedelta(seconds=self.settings.source_result_seconds),
                execution_expires_at=item.deadline,
                state="ready",
                reason=None,
                counters=counts,
                selection_bytes=selection,
                observation_bytes=0,
                metadata_bytes=metadata,
                step=0,
                scan_finished=False,
                coverage="partial",
            )
            with self.lock:
                self.executions[preview_id] = item
            return repo.insert_preview(row)

        try:
            row = self._run(
                token, "sources.preview.create", op, scope=scope, csrf=csrf, recover=True
            )
            assert isinstance(row, dict)
            self._arm(preview_id, item)
            return self._snapshot(row)
        except Exception:
            self._drop(preview_id)
            close_stream(item.stream)
            raise

    def preview(self, token: str, preview: UUID) -> Record:
        return self._snapshot(self._preview(token, preview))

    @staticmethod
    def _observation(entry: Record, convention: str) -> Record:
        path = validate_components(entry["path_components"])
        kind = entry["kind"]
        if kind not in {"directory", "pdf", "file", "excluded", "error"}:
            raise SourceFault("unsafe_entry")
        name = entry["name"]
        hidden_unsafe = (
            name == "" and kind == "excluded" and entry.get("reason") == "unsupported_name"
        )
        if (
            not isinstance(name, str)
            or (not hidden_unsafe and not name.isprintable())
            or len(name) > 255
        ):
            raise SourceFault("unsupported_name")
        code, reason = None, entry.get("reason")
        if kind == "pdf" and convention == "filename_v1":
            try:
                code = document_code(name)
            except IntakeFault:
                reason = "unsupported_name"
        size = entry.get("size_bytes")
        if size is not None and (not isinstance(size, int) or size < 0):
            raise SourceFault("unsafe_entry")
        return dict(
            path_components=path,
            name=name,
            kind=kind,
            size_bytes=size,
            mtime_ns=entry.get("mtime_ns"),
            reason=reason,
            code_candidate=code,
            potential_duplicate=None if convention == "not_checked" or code is None else False,
        )

    @staticmethod
    def _count(counts: Record, entry: Record) -> None:
        counts["observed_entries"] += 1
        if entry["name"].lower().endswith(".pdf"):
            counts["pdf_named_entries"] += 1
        if entry["kind"] == "pdf":
            counts["regular_pdf_candidates"] += 1
            if entry["size_bytes"] is None:
                counts["unknown_size_count"] += 1
            else:
                counts["known_size_bytes"] += entry["size_bytes"]
        if entry["kind"] == "excluded":
            counts["excluded_entries"] += 1
            counts["incomplete"] = True
        if entry["kind"] == "error":
            counts["access_error_count"] += 1
            counts["incomplete"] = True

    def continue_preview(self, token: str, csrf: str, preview: UUID, cursor: str) -> Record:
        original = self._preview(token, preview, csrf)
        session = digest(token)
        with self.lock:
            replay = self.replays.get(cursor)
            if (
                replay
                and replay[:3] == (original["actor_id"], session, preview)
                and replay[3] > self.clock()
            ):
                return replay[4]
            item = self.executions.get(preview)
            if item is None or (item.actor, item.session, item.cursor) != (
                original["actor_id"],
                session,
                cursor,
            ):
                raise ConflictError("Execution cursor unavailable")
            if item.busy:
                raise ConflictError("Exploration step busy")
            if original["state"] not in {"ready", "paused"}:
                raise ConflictError("Exploration unavailable")
            item.busy = True

        def claim(repo: Repository, actor: User, ctx: Record | None) -> Record:
            assert ctx is not None
            self._preview_policy(ctx)
            if ctx["step"] != original["step"] or ctx["state"] not in {"ready", "paused"}:
                raise ConflictError("Exploration step busy")
            return repo.update_preview(preview, state="scanning")

        try:
            self._run(token, "sources.preview.step.claim", claim, preview=preview, csrf=csrf)
            entries: list[Record] = []
            finished, stop = False, None
            try:
                self.storage.validate(item.binding)
                end = time.monotonic() + self.settings.source_step_seconds
                for _ in range(self.settings.source_step_entries):
                    if time.monotonic() >= end:
                        break
                    try:
                        entry = self._observation(next(item.stream), original["code_convention"])
                    except StopIteration:
                        finished = True
                        break
                    entries.append(entry)
                    if entry["kind"] == "error" and entry["reason"] in {
                        "source_unavailable",
                        "source_changed",
                        "resource_limit",
                    }:
                        stop = entry["reason"]
                        break
                self.storage.validate(item.binding)
                self._binding(original)
            except SourceFault as exc:
                stop = exc.reason

            def publish(repo: Repository, actor: User, ctx: Record | None) -> Record:
                assert ctx is not None
                self._preview_policy(ctx)
                if ctx["step"] != original["step"] or ctx["state"] != "scanning":
                    raise ConflictError("Exploration changed")
                with self.lock:
                    if self.executions.get(preview) is not item:
                        raise ConflictError("Execution cursor unavailable")
                counts, retained = dict(ctx["counters"]), []
                observation_bytes = ctx["observation_bytes"]
                total_other = repo.total_metadata_bytes() - ctx["metadata_bytes"]
                reason = stop
                for entry in entries:
                    candidate = dict(counts)
                    self._count(candidate, entry)
                    keep = entry["kind"] in {"pdf", "excluded", "error"}
                    payload_size = encoded(entry) if keep else 0
                    candidate["observations"] += int(keep)
                    # Reserve bounded cause/duplicate-counter growth before retaining a row.
                    size = (
                        ctx["selection_bytes"]
                        + observation_bytes
                        + payload_size
                        + encoded(candidate)
                    )
                    if (
                        size + 128 > self.settings.source_preview_bytes
                        or total_other + size + 128 > self.settings.source_total_bytes
                    ):
                        reason = "metadata_quota"
                        break
                    counts = candidate
                    if keep:
                        retained.append(
                            dict(
                                payload=entry,
                                code_candidate=entry["code_candidate"],
                                metadata_bytes=payload_size,
                            )
                        )
                        observation_bytes += payload_size
                repo.append_observations(preview, ctx["counters"]["observations"] + 1, retained)
                if ctx["code_convention"] == "filename_v1":
                    counts["potential_duplicate_codes"] = repo.duplicate_count(
                        preview, ctx["fonds_id"]
                    )
                state = "interrupted" if reason else "finished" if finished else "paused"
                counts["stop_reason"] = reason
                size = ctx["selection_bytes"] + observation_bytes + encoded(counts)
                if (
                    size > self.settings.source_preview_bytes
                    or total_other + size > self.settings.source_total_bytes
                ):
                    raise ConflictError("Metadata quota exhausted")
                return repo.update_preview(
                    preview,
                    state=state,
                    reason=reason,
                    counters=counts,
                    metadata_bytes=size,
                    observation_bytes=observation_bytes,
                    step=ctx["step"] + 1,
                    execution_expires_at=self._ttl(),
                    scan_finished=finished and reason is None,
                    coverage="complete"
                    if finished and reason is None and not counts["incomplete"]
                    else "partial",
                )

            row = self._run(token, "sources.preview.step", publish, preview=preview, csrf=csrf)
            assert isinstance(row, dict)
            with self.lock:
                item.busy = False
                item.cursor, item.deadline = secrets.token_urlsafe(32), self._ttl()
                response = self._snapshot(row)
                if len(self.replays) >= 128:
                    self.replays.pop(next(iter(self.replays)))
                self.replays = {
                    key: value for key, value in self.replays.items() if value[2] != preview
                }
                self.replays[cursor] = (item.actor, session, preview, item.deadline, response)
            if row["state"] in ACTIVE:
                self._arm(preview, item)
            else:
                self._drop(preview)
            return response
        except Exception:
            self._drop(preview)
            close_stream(item.stream)
            raise

    def cancel_preview(self, token: str, csrf: str, preview: UUID) -> Record:
        self._preview(token, preview, csrf)

        def op(repo: Repository, actor: User, ctx: Record | None) -> Record:
            assert ctx is not None
            self._preview_policy(ctx)
            return (
                repo.update_preview(preview, state="cancelled", reason="cancelled")
                if ctx["state"] in ACTIVE
                else ctx
            )

        row = self._run(token, "sources.preview.cancel", op, preview=preview, csrf=csrf)
        self._drop(preview)
        with self.lock:
            self.replays = {
                key: value for key, value in self.replays.items() if value[2] != preview
            }
        assert isinstance(row, dict)
        return self._snapshot(row)

    def entries(
        self, token: str, csrf: str, preview: UUID, cursor: str | None = None, limit: int = 20
    ) -> Record:
        row = self._preview(token, preview, csrf)
        self._page(limit)
        session, after = digest(token), 0
        if cursor:
            with self.lock:
                reader = self.readers.get(cursor)
            if (
                reader is None
                or reader[:3] != (row["actor_id"], session, preview)
                or reader[4] != limit
                or reader[5] <= self.clock()
            ):
                raise ConflictError("Read cursor unavailable")
            after = reader[3]

        def op(repo: Repository, actor: User, ctx: Record | None) -> list[Record]:
            assert ctx is not None
            self._preview_policy(ctx)
            return repo.observations(preview, after, limit + 1, ctx["fonds_id"])

        rows = self._run(token, "sources.preview.entries", op, preview=preview, csrf=csrf)
        assert isinstance(rows, list)
        next_cursor = None
        if len(rows) > limit:
            next_cursor = secrets.token_urlsafe(32)
            with self.lock:
                if len(self.readers) >= 256:
                    self.readers.pop(next(iter(self.readers)))
                self.readers[next_cursor] = (
                    row["actor_id"],
                    session,
                    preview,
                    rows[limit - 1]["ordinal"],
                    limit,
                    self._ttl(),
                )
        return dict(
            entries=[
                dict(item["payload"], potential_duplicate=item["potential_duplicate"])
                for item in rows[:limit]
            ],
            next_cursor=next_cursor,
        )
