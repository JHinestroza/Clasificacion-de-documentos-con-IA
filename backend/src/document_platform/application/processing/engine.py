"""Idempotent document handler; no HTTP controller or Celery dependency."""

import hashlib
import json
from uuid import UUID

from document_platform.application.ingestion.ports import Storage as IntakeStorage
from document_platform.application.processing.ports import (
    ProcessLock,
    Provider,
    Storage,
    UnitOfWork,
)
from document_platform.config import Settings
from document_platform.domain.ingestion.models import IntakeFault
from document_platform.domain.processing.models import (
    ProcessingFault,
    Profile,
    Record,
    validate_result,
)


class Deferred(Exception):
    """A committed outbox row will deliver this attempt again at its due time."""


class ProcessingEngine:
    def __init__(
        self,
        uow: UnitOfWork,
        intake: IntakeStorage,
        artifacts: Storage,
        provider: Provider,
        lock: ProcessLock,
        settings: Settings,
    ) -> None:
        self.uow, self.intake, self.artifacts = uow, intake, artifacts
        self.provider, self.lock, self.settings = provider, lock, settings

    def _renew(self, context: Record) -> Record:
        with self.uow() as repo:
            return repo.renew(
                context["job_id"], context["lease_token"], self.settings.ai_lease_seconds
            )

    def _reconcile(self, context: Record) -> Record:
        with self.uow() as repo:
            moves = repo.moves(context["job_id"])
        for move in moves:
            with self.uow() as repo:
                repo.fenced(context["job_id"], context["lease_token"])
            blocked = None
            try:
                path = (
                    move["source"]
                    if self.intake.path(move["source"]).exists()
                    else move["destination"]
                )
                with self.intake.read_guard(path):
                    if self.intake.inspect(path)[1] != move["sha256"]:
                        raise ProcessingFault("changed")
                    self.intake.complete_move(
                        move["source"], move["destination"], move["fingerprint"]
                    )
                    if self.intake.inspect(move["destination"])[1] != move["sha256"]:
                        raise ProcessingFault("changed")
            except IntakeFault as error:
                blocked = str(error)
            except ProcessingFault as error:
                blocked = error.reason
            except OSError:
                blocked = "storage_unavailable"
            with self.uow() as repo:
                repo.fenced(context["job_id"], context["lease_token"])
                if blocked == "busy":
                    repo.defer(context, context["lease_token"], 5, reason="busy")
                else:
                    repo.finish_processing_move(move, blocked)
            if blocked == "busy":
                raise Deferred
            if blocked or move["target"] != "running":
                break
        with self.uow() as repo:
            fresh = repo.execution(context["job_id"])
            assert fresh is not None
            return fresh

    def _stage(self, context: Record, value: Record | None, reason: str | None) -> str:
        with self.uow() as repo:
            context = repo.fenced(context["job_id"], context["lease_token"])
        try:
            size, sha, proof = self.intake.inspect(context["relative_path"])
            if sha != context["sha256"] or size != context["size_bytes"]:
                raise ProcessingFault("changed")
        except (IntakeFault, OSError, ProcessingFault):
            with self.uow() as repo:
                repo.block_without_move(context, "changed")
            return "blocked"
        area, target = ("failed", "failed") if reason else ("success", "succeeded")
        destination = f"{context['storage_key']}/{area}/{context['job_id']}.pdf"
        with self.uow() as repo:
            if reason is None:
                repo.renew(
                    context["job_id"], context["lease_token"], self.settings.ai_lease_seconds
                )
            repo.finish(context, value, reason)
            repo.prepare_move(context, destination, proof, target)
        return str(self._reconcile(context)["state"])

    def _call(
        self,
        context: Record,
        profile: Profile,
        ordinal: int,
        sha: str,
        pages: int,
        *,
        pdf: bytes | None = None,
        fragments: list[Record] | None = None,
    ) -> Record:
        with self.uow() as repo:
            repo.renew(context["job_id"], context["lease_token"], self.settings.ai_lease_seconds)
            previous = repo.calls(context["job_id"], ordinal)
            if any(row["input_hash"] != sha for row in previous):
                raise ProcessingFault("plan_changed")
            completed = next((row for row in previous if row["state"] == "completed"), None)
            if completed is None:
                if any(row["state"] in {"sent", "unknown"} for row in previous):
                    raise ProcessingFault("provider_outcome_unknown")
                all_calls = repo.calls(context["job_id"])
                if len(all_calls) >= self.settings.ai_max_calls:
                    raise ProcessingFault("call_budget")
                if len(previous) >= 3:
                    raise ProcessingFault("provider_transient")
                call_id = repo.begin_call(context["job_id"], context["lease_token"], ordinal, sha)
        if completed is not None:
            return validate_result(
                self.artifacts.load_artifact(
                    completed["artifact_path"], completed["artifact_hash"]
                ),
                profile,
                pages,
                final=False,
            )
        try:
            reply = self.provider.analyze(
                profile,
                context["model"],
                pages,
                call_id,
                pdf=pdf,
                fragments=fragments,
            )
            value = validate_result(reply.data, profile, pages, final=False)
            relative, digest = self.artifacts.save_artifact(context["job_id"], call_id, value)
        except (ProcessingFault, OSError) as error:
            fault = (
                error
                if isinstance(error, ProcessingFault)
                else ProcessingFault("storage_unavailable")
            )
            deferred = False
            with self.uow() as repo:
                repo.fenced(context["job_id"], context["lease_token"])
                repo.finish_call(
                    call_id,
                    "unknown" if fault.reason == "provider_outcome_unknown" else "rejected",
                    reason=fault.reason,
                )
                if (
                    fault.reason == "provider_transient"
                    and len(previous) < 2
                    and (len(all_calls) + 1 < self.settings.ai_max_calls)
                ):
                    repo.defer(context, context["lease_token"], fault.delay or 5)
                    deferred = True
            if deferred:
                raise Deferred from None
            raise fault from None
        with self.uow() as repo:
            repo.fenced(context["job_id"], context["lease_token"])
            repo.finish_call(
                call_id,
                "completed",
                usage=reply.usage,
                request_id=reply.request_id,
                artifact_path=relative,
                artifact_hash=digest,
            )
        return value

    def _analyze(self, context: Record) -> str:
        context = self._renew(context)
        if context["definition"] is None:
            raise ProcessingFault("profile_missing")
        profile = Profile.model_validate(context["definition"])
        with self.intake.read_guard(context["relative_path"]):
            if context["relative_path"].split("/")[1] == "failed":
                _, sha, proof = self.intake.inspect(context["relative_path"])
                if sha != context["sha256"]:
                    raise ProcessingFault("changed")
                with self.uow() as repo:
                    repo.prepare_move(
                        context,
                        f"{context['storage_key']}/processing/{context['job_id']}.pdf",
                        proof,
                        "running",
                    )
                context = self._reconcile(context)
            fragments = self.artifacts.prepare(
                context["relative_path"],
                context["job_id"],
                context["sha256"],
                context["pages"],
            )
            if len(fragments) + (len(fragments) > 1) > self.settings.ai_max_calls:
                raise ProcessingFault("call_budget")
            values = []
            for index, part in enumerate(fragments, 1):
                self._renew(context)
                if self.intake.inspect(context["relative_path"])[1] != context["sha256"]:
                    raise ProcessingFault("changed")
                content = part.path.read_bytes()
                if hashlib.sha256(content).hexdigest() != part.sha256:
                    raise ProcessingFault("changed")
                call_hash = hashlib.sha256(
                    f"{part.first}:{part.last}:{part.sha256}".encode()
                ).hexdigest()
                value = self._call(
                    context, profile, index, call_hash, part.last - part.first + 1, pdf=content
                )
                for field in value["fields"].values():
                    field["pages"] = [number + part.first - 1 for number in field["pages"]]
                values.append(value)
            if len(values) == 1:
                result = values[0]
            else:
                serialized = json.dumps(values, sort_keys=True, ensure_ascii=False, allow_nan=False)
                digest = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
                result = self._call(context, profile, 0, digest, context["pages"], fragments=values)
            validate_result(result, profile, context["pages"])
            return self._stage(context, result, None)

    def process(self, payload: Record) -> str:
        """Handle only a bound ID envelope. The caller owns delivery acknowledgement."""
        if not self.settings.ai_enabled:
            return "disabled"
        keys = {
            "version",
            "event_id",
            "job_id",
            "document_id",
            "fonds_id",
            "batch_id",
            "correlation_id",
        }
        try:
            if (
                set(payload) != keys
                or type(payload["version"]) is not int
                or payload["version"] != 1
            ):
                return "ignored"
            ids = {key: UUID(value) for key, value in payload.items() if key != "version"}
        except (ValueError, TypeError, AttributeError):
            return "ignored"
        with self.lock() as acquired:
            if not acquired:
                return "busy"
            with self.uow() as repo:
                job = repo.job(ids["job_id"])
                if job is None or any(
                    ids[key] != job[column]
                    for key, column in (
                        ("document_id", "document_id"),
                        ("fonds_id", "fonds_id"),
                        ("batch_id", "batch_id"),
                        ("correlation_id", "item_id"),
                    )
                ):
                    return "ignored"
                context = repo.claim(
                    ids["job_id"], self.settings.ai_model, self.settings.ai_lease_seconds
                )
                if context is None:
                    existing = repo.execution(ids["job_id"])
                    return str(existing["state"]) if existing else "ignored"
            try:
                context = self._reconcile(context)
                if context["state"] in {"succeeded", "failed", "blocked"}:
                    return str(context["state"])
                return self._analyze(context)
            except Deferred:
                return "waiting"
            except ProcessingFault as error:
                if error.reason == "lease_lost":
                    return "lease_lost"
                return self._stage(context, None, error.reason)
            except IntakeFault as error:
                return self._stage(context, None, str(error))
            except OSError:
                return self._stage(context, None, "storage_unavailable")
            except Exception:
                reason = "internal_failure"
                with self.uow() as repo:
                    repo.fenced(context["job_id"], context["lease_token"])
                    for call in repo.calls(context["job_id"]):
                        if call["state"] == "sent":
                            reason = "provider_outcome_unknown"
                            repo.finish_call(call["id"], "unknown", reason=reason)
                return self._stage(context, None, reason)
