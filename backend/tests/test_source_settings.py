"""Validated source budgets stay opt-in and cannot exceed approved execution bounds."""

import pytest
from pydantic import ValidationError

from document_platform.config import Settings


def test_empty_source_registry_disables_roots(settings_values):
    values = Settings(**settings_values, source_bindings_file="")
    assert values.source_bindings_file is None
    assert values.source_step_entries == 1000


@pytest.mark.parametrize(
    "changes",
    [
        {"source_preview_bytes": 2048, "source_total_bytes": 1024},
        {"source_cursor_seconds": 900, "source_result_seconds": 899},
        {"source_step_seconds": 12},
        {"source_max_depth": 129},
        {"source_max_active": 3},
    ],
)
def test_source_budgets_reject_unsafe_or_inconsistent_limits(settings_values, changes):
    with pytest.raises(ValidationError):
        Settings(**settings_values, **changes)
