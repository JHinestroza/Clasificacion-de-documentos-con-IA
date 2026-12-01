"""Portable source names and bounded public faults, independent of filesystem paths."""

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

Record = dict[str, Any]
SAFE_REASONS = frozenset(
    {
        "unsafe_path",
        "unsupported_name",
        "source_unavailable",
        "source_changed",
        "source_not_read_only",
        "unsupported_origin",
        "resource_limit",
        "invalid_binding",
        "access_denied",
        "unsafe_entry",
        "hardlink",
        "submount",
    }
)
REFERENCE = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}")
RESERVED = frozenset({"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"})
DEVICE = re.compile(r"(?:COM|LPT)[1-9¹²³]", re.IGNORECASE)


@dataclass(frozen=True)
class Binding:
    """Private operator binding; root never appears in a public representation."""

    ref: str
    revision: int
    fingerprint: str
    root: Path = field(repr=False)
    dev: int
    ino: int


class SourceFault(Exception):
    """A stable public cause; never preserve raw filesystem/configuration errors."""

    def __init__(self, reason: str) -> None:
        self.reason = reason if reason in SAFE_REASONS else "source_unavailable"
        super().__init__(self.reason)


def validate_components(value: object) -> list[str]:
    """Keep supplied spelling; reject aliases and unsupported portable components."""
    if not isinstance(value, list) or len(value) > 128:
        raise SourceFault("unsafe_path")
    result: list[str] = []
    total = 0
    for part in value:
        if not isinstance(part, str) or not part or len(part) > 255:
            raise SourceFault("unsupported_name")
        if not part.isprintable() or part in {".", ".."} or part[-1:] in {" ", "."}:
            raise SourceFault("unsupported_name")
        if any(c in part for c in '/\\:<>"|?*'):
            raise SourceFault("unsupported_name")
        stem = part.split(".", 1)[0].upper()
        if stem in RESERVED or DEVICE.fullmatch(stem):
            raise SourceFault("unsupported_name")
        try:
            total += len(part.encode("utf-8")) + 1
        except UnicodeError:
            raise SourceFault("unsupported_name") from None
        if total > 8192:
            raise SourceFault("unsafe_path")
        result.append(part)
    return result
