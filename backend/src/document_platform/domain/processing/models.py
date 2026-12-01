"""Bounded profile schemas and factual-result shape validation."""

import json
import math
import re
from datetime import date
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

Record = dict[str, Any]
# New profile definitions cannot claim authority over administrative data.
# Historical Profile parsing remains unchanged for previously saved definitions/results.
ADMINISTRATIVE_FIELD_KEYS = frozenset(
    {
        "series",
        "serie",
        "series_id",
        "series_revision",
        "series_name",
        "serie_id",
        "box_number",
        "box",
        "caja",
        "folder_number",
        "folder_name",
        "carpeta",
        "numero_carpeta",
        "nombre_carpeta",
        "document_number",
        "numero_documento",
        "no_documento",
        "source_id",
        "source_relative_path",
        "source_fingerprint",
        "original_name",
        "relative_path",
        "sha256",
        "size_bytes",
        "document_id",
        "fonds_id",
    }
)
CAUSES = frozenset(
    {
        "ai_disabled",
        "financial_approval_required",
        "profile_missing",
        "access_revoked",
        "provider_input_limit",
        "provider_auth",
        "provider_model",
        "plan_changed",
        "provider_quota",
        "provider_transient",
        "provider_refused",
        "provider_outcome_unknown",
        "invalid_metadata",
        "missing_required_metadata",
        "provider_incomplete",
        "call_budget",
        "changed",
        "unsafe_path",
        "busy",
        "storage_unavailable",
        "move_conflict",
        "parser_limit",
        "invalid_pdf",
        "internal_failure",
        "lease_lost",
    }
)


class ProcessingFault(Exception):
    """Allowlisted cause, never a document or raw provider error."""

    def __init__(self, reason: str, delay: int = 0) -> None:
        self.reason = reason if reason in CAUSES else "internal_failure"
        self.delay = max(0, min(delay, 300))
        super().__init__(self.reason)


class MetadataField(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    key: str = Field(pattern=r"^[a-z][a-z0-9_]{0,47}$")
    label: str = Field(min_length=1, max_length=100)
    type: Literal["string", "date", "string_list", "integer", "number", "boolean"]
    required: bool = False
    max_length: int = Field(default=1000, ge=1, le=10000)
    max_items: int = Field(default=100, ge=1, le=200)
    choices: list[str] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def validate_field(self) -> Self:
        if self.key in {"code", "codigo", "codigo_documental", "fonds", "fondo", "document_id"}:
            raise ValueError("Canonical identity cannot be a metadata field")
        if self.choices and (
            self.type != "string"
            or any(not x.strip() or len(x) > self.max_length for x in self.choices)
        ):
            raise ValueError("Invalid choices")
        return self


class Profile(BaseModel):
    """Generate provider schema and local validator from the same field definitions."""

    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)
    name: str = Field(min_length=1, max_length=100)
    instructions: str = Field(min_length=1, max_length=16000, repr=False)
    fields: list[MetadataField] = Field(min_length=1, max_length=32)

    @model_validator(mode="after")
    def unique_fields(self) -> Self:
        if len({f.key for f in self.fields}) != len(self.fields):
            raise ValueError("Repeated field")
        if (
            not self.name.strip()
            or not self.instructions.strip()
            or any(not f.label.strip() for f in self.fields)
        ):
            raise ValueError("Invalid profile text")
        texts = [
            self.name,
            self.instructions,
            *[f.label for f in self.fields],
            *[choice for f in self.fields for choice in f.choices],
        ]
        for text in texts:
            if "\0" in text:
                raise ValueError("Invalid profile text")
            text.encode("utf-8")
        if len(self.model_dump_json().encode("utf-8")) > 65536:
            raise ValueError("Profile exceeds configured size")
        return self

    def schema_for_provider(self) -> Record:
        properties: Record = {}
        for field in self.fields:
            kind = {
                "string": "string",
                "date": "string",
                "string_list": "array",
                "integer": "integer",
                "number": "number",
                "boolean": "boolean",
            }[field.type]
            shape: Record = {"type": [kind, "null"]}
            if kind == "array":
                shape["items"] = {"type": "string"}
            if field.choices:
                shape["enum"] = [*field.choices, None]
            properties[field.key] = {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "value": shape,
                    "pages": {
                        "type": "array",
                        "items": {"type": "integer"},
                    },
                },
                "required": ["value", "pages"],
            }
        return {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "fields": {
                    "type": "object",
                    "properties": properties,
                    "required": list(properties),
                    "additionalProperties": False,
                },
                "warnings": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["fields", "warnings"],
        }


def profile_for_new_version(definition: Record) -> Profile:
    """Validate new editable profiles without reinterpreting historical definitions."""
    profile = Profile.model_validate(definition)
    if any(field.key in ADMINISTRATIVE_FIELD_KEYS for field in profile.fields):
        raise ProcessingFault("invalid_metadata")
    return profile


def decode_result(text: str) -> Record:
    """Reject duplicate JSON keys and non-finite numbers."""

    def pairs(values: list[tuple[str, Any]]) -> Record:
        result: Record = {}
        for key, value in values:
            if key in result:
                raise ValueError("Repeated key")
            result[key] = value
        return result

    def constant(value: str) -> None:
        raise ValueError("Non-finite number")

    try:
        if len(text.encode("utf-8")) > 1_000_000:
            raise ValueError("Response too large")
        result = json.loads(text, object_pairs_hook=pairs, parse_constant=constant)
        if not isinstance(result, dict):
            raise ValueError("Object required")
        return result
    except (ValueError, TypeError, RecursionError):
        raise ProcessingFault("invalid_metadata") from None


def validate_result(value: Record, profile: Profile, pages: int, *, final: bool = True) -> Record:
    """Check types, field limits and citation ranges, not semantic truth."""
    try:
        if set(value) != {"fields", "warnings"}:
            raise ValueError
        fields, warnings = value["fields"], value["warnings"]
        if not isinstance(fields, dict) or set(fields) != {f.key for f in profile.fields}:
            raise ValueError
        if (
            not isinstance(warnings, list)
            or len(warnings) > 20
            or any(not isinstance(w, str) or len(w) > 500 for w in warnings)
        ):
            raise ValueError
        for field in profile.fields:
            row = fields[field.key]
            if not isinstance(row, dict) or set(row) != {"value", "pages"}:
                raise ValueError
            data, cites = row["value"], row["pages"]
            if (
                not isinstance(cites, list)
                or len(cites) > pages
                or any(type(n) is not int or not 1 <= n <= pages for n in cites)
                or len(set(cites)) != len(cites)
            ):
                raise ValueError
            absent = (
                data is None
                or (field.type in {"string", "date"} and data == "")
                or (field.type == "string_list" and data == [])
            )
            if (not absent and not cites) or (absent and cites):
                raise ValueError
            if absent:
                if data == "" and field.type in {"string", "date"}:
                    row["value"] = None
                if final and field.required:
                    raise ProcessingFault("missing_required_metadata")
                continue
            if field.type in {"string", "date"}:
                if not isinstance(data, str) or not data.strip() or len(data) > field.max_length:
                    raise ValueError
                if field.choices and data not in field.choices:
                    raise ValueError
                if field.type == "date":
                    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", data):
                        raise ValueError
                    date.fromisoformat(data)
            elif field.type == "string_list":
                if (
                    not isinstance(data, list)
                    or len(data) > field.max_items
                    or any(
                        not isinstance(x, str) or not x.strip() or len(x) > field.max_length
                        for x in data
                    )
                ):
                    raise ValueError
            elif (
                field.type == "integer"
                and type(data) is not int
                or field.type == "number"
                and type(data) not in (int, float)
                or field.type == "boolean"
                and type(data) is not bool
            ):
                raise ValueError
            if field.type == "number" and not math.isfinite(data):
                raise ValueError
        for row in fields.values():
            data = row["value"]
            texts = data if isinstance(data, list) else [data] if isinstance(data, str) else []
            for text in [*texts, *warnings]:
                if "\0" in text:
                    raise ValueError
                text.encode("utf-8")
        return value
    except (ValueError, TypeError, KeyError, OverflowError):
        raise ProcessingFault("invalid_metadata") from None
