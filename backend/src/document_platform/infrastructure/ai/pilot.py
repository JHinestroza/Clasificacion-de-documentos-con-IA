"""Deny paid calls without a fresh, job-bound operator approval; never refill credits."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from document_platform.application.processing.ports import Provider, Reply, UnitOfWork
from document_platform.config import Settings
from document_platform.domain.processing.models import ProcessingFault, Profile, Record

PILOT_MODEL = "gpt-5.4-mini-2026-03-17"
# Only the original synthetic letter and its explicit comparison copy are selectable.
PILOT_CODES = ("PILOT001", "PILOT002")


class PaymentApproval(BaseModel):
    """One document, one request and at most the approved five-dollar allowance."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True, strict=True)
    version: int = 1
    approved: bool
    job_id: str
    document_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    profile_id: str
    model: str
    max_calls: int = 1
    budget_usd: str
    reservation_usd: str = "1.00"
    price_reviewed_on: str = "2026-11-26"
    expires_at: str
    approved_by: str = Field(min_length=1, max_length=100)
    reason: str = Field(min_length=3, max_length=500)

    @field_validator("job_id", "profile_id")
    @classmethod
    def uuid_value(cls, value: str) -> str:
        return str(UUID(value))

    @model_validator(mode="after")
    def fixed_initial_limits(self) -> "PaymentApproval":
        try:
            budget = Decimal(self.budget_usd)
        except InvalidOperation:
            raise ValueError("Invalid pilot amount") from None
        if (
            not budget.is_finite()
            or self.version != 1
            or not self.approved
            or self.max_calls != 1
            or self.model != PILOT_MODEL
            or self.reservation_usd != "1.00"
            or not Decimal("1") <= budget <= Decimal("5")
        ):
            raise ValueError("Invalid pilot approval")
        value = datetime.fromisoformat(self.expires_at)
        if value.tzinfo is None:
            raise ValueError("Timezone required")
        return self


def read_approval(path: Path | None) -> PaymentApproval:
    try:
        if path is None or path.is_symlink() or path.stat().st_size > 8192:
            raise ValueError
        approval = PaymentApproval.model_validate_json(path.read_bytes())
        now = datetime.now(UTC)
        reviewed = datetime.fromisoformat(approval.price_reviewed_on).replace(tzinfo=UTC)
        if not now < datetime.fromisoformat(approval.expires_at) <= now + timedelta(
            hours=2
        ) or not timedelta(0) <= now - reviewed < timedelta(days=7):
            raise ValueError
        return approval
    except Exception:
        raise ProcessingFault("financial_approval_required") from None


class ApprovedPilotProvider:
    """Check durable intents, not an in-memory counter that resets on container restart."""

    def __init__(self, settings: Settings, uow: UnitOfWork, delegate: Provider) -> None:
        self.settings, self.uow, self.delegate = settings, uow, delegate

    def analyze(
        self,
        profile: Profile,
        model: str,
        pages: int,
        call_id: UUID,
        *,
        pdf: bytes | None = None,
        fragments: list[Record] | None = None,
    ) -> Reply:
        settings = self.settings
        approval = read_approval(settings.pilot_approval_file)
        if (
            settings.deployment != "pilot"
            or settings.db_host != "postgres-pilot"
            or settings.broker_vhost != "document_platform_pilot"
            or not settings.pilot_allow_paid
            or model != approval.model
            or settings.ai_max_calls != 1
            or settings.ai_max_fragments != 1
            or settings.ai_max_output_tokens > 4096
            or pages != 1
            or fragments is not None
            or pdf is None
            or len(pdf) > 1_000_000
        ):
            raise ProcessingFault("financial_approval_required")
        with self.uow() as repo:
            context = repo.call_context(call_id)
        if (
            not context
            or str(context["job_id"]) != approval.job_id
            or str(context["profile_id"]) != approval.profile_id
            or context["sha256"] != approval.document_sha256
            or context["model"] != model
            or context["state"] != "sent"
            or context["pages"] != 1
            or context["calls"] != 1
            or Decimal(context["pilot_calls"]) * Decimal(approval.reservation_usd)
            > Decimal(approval.budget_usd)
        ):
            raise ProcessingFault("financial_approval_required")
        return self.delegate.analyze(profile, model, pages, call_id, pdf=pdf, fragments=fragments)
