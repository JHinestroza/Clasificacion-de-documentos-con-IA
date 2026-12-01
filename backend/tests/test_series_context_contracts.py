"""Synthetic F010A input contracts: full snapshots and official text remain explicit."""

import pytest
from pydantic import ValidationError

from document_platform.api.ingestion import ContextInput, SeriesRevisionInput
from document_platform.domain.ingestion.models import IntakeFault, administrative_text


def snapshot():
    return {
        "expected_revision": 0,
        "series_id": None,
        "box_number": "003",
        "folder_number": "001",
        "folder_name": "Carpeta sintética",
        "document_number": None,
        "reason": "Datos proporcionados por el archivista",
    }


def test_context_snapshot_preserves_textual_numbers_and_null():
    value = ContextInput.model_validate(snapshot()).model_dump()
    assert value["box_number"] == "003" and value["folder_number"] == "001"
    assert value["document_number"] is None
    assert administrative_text(" 003-A ", 100) == " 003-A "


@pytest.mark.parametrize(
    "change",
    [
        {"expected_revision": True},
        {"expected_revision": -1},
        {"box_number": 3},
        {"code": "REPLACE"},
        {"fonds_id": "11111111-1111-4111-8111-111111111111"},
    ],
)
def test_context_rejects_identity_injection_and_coerced_revision(change):
    with pytest.raises(ValidationError):
        ContextInput.model_validate(snapshot() | change)


def test_context_requires_complete_snapshot():
    value = snapshot()
    del value["folder_name"]
    with pytest.raises(ValidationError):
        ContextInput.model_validate(value)


@pytest.mark.parametrize("value", ["", "   ", "Caja\n003", "Caja\x00", 3])
def test_administrative_text_rejects_ambiguous_or_control_values(value):
    with pytest.raises(IntakeFault, match="invalid_context"):
        administrative_text(value, 100)


def test_series_activity_is_not_coerced():
    with pytest.raises(ValidationError):
        SeriesRevisionInput.model_validate(
            {
                "name": "Correspondencia sintética",
                "active": 1,
                "expected_revision": 1,
                "reason": "Corrección sintética",
            }
        )
