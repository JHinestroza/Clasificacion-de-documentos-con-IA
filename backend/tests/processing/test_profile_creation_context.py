"""New profile authority is bounded without breaking historical metadata contracts."""

import pytest

from document_platform.domain.processing.models import (
    ProcessingFault,
    Profile,
    profile_for_new_version,
    validate_result,
)


def definition(key):
    return {
        "name": "Perfil sintético histórico",
        "instructions": "Fixture simulada; no usar como criterio institucional.",
        "fields": [{"key": key, "label": "Dato sintético", "type": "string"}],
    }


@pytest.mark.parametrize(
    "key",
    [
        "series_id",
        "serie",
        "box_number",
        "caja",
        "folder_number",
        "folder_name",
        "document_number",
        "source_id",
        "source_relative_path",
        "sha256",
    ],
)
def test_new_profile_cannot_write_administrative_fields(key):
    with pytest.raises(ProcessingFault, match="invalid_metadata"):
        profile_for_new_version(definition(key))


def test_historical_profile_result_and_provider_schema_stay_interpretable():
    profile = Profile.model_validate(definition("serie"))
    value = {
        "fields": {"serie": {"value": "Propuesta antigua sintética", "pages": [1]}},
        "warnings": [],
    }
    assert validate_result(value, profile, 1) == value
    assert "serie" in profile.schema_for_provider()["properties"]["fields"]["properties"]


@pytest.mark.parametrize("key", ["titulo", "autor", "fuente", "remitente"])
def test_descriptive_fields_remain_configurable(key):
    assert profile_for_new_version(definition(key)).fields[0].key == key
