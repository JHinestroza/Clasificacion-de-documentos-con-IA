"""Local business validation and SDK HTTP contracts; no paid service calls."""

import json
import ssl
from uuid import uuid4

import httpx2
import pytest
from pydantic import ValidationError

from document_platform.domain.processing.models import (
    ProcessingFault,
    Profile,
    decode_result,
    validate_result,
)
from document_platform.infrastructure.ai.openai import OpenAIProvider

from .conftest import sample


def test_profile_schema_and_optional_absence(profile):
    value = sample(profile)
    value["fields"]["fecha"] = {"value": None, "pages": []}
    assert validate_result(value, profile, 1) == value
    schema = profile.schema_for_provider()
    assert schema["additionalProperties"] is False
    assert schema["properties"]["fields"]["required"] == ["titulo", "fecha", "personas"]


@pytest.mark.parametrize(
    "mutate",
    [
        lambda v: v.update(unexpected="extra"),
        lambda v: v["fields"].update(code={"value": "CAB01", "pages": [1]}),
        lambda v: v["fields"]["titulo"].update(pages=[0]),
        lambda v: v["fields"]["titulo"].update(pages=[2]),
        lambda v: v["fields"]["titulo"].update(pages=[True]),
        lambda v: v["fields"]["titulo"].update(pages=[1, 1]),
        lambda v: v["fields"]["titulo"].update(pages=[]),
        lambda v: v["fields"]["fecha"].update(value="2020-02-31"),
        lambda v: v["fields"]["personas"].update(value="not a list"),
        lambda v: v.update(warnings=["x" * 501]),
    ],
)
def test_invalid_metadata_never_passes(profile, mutate):
    value = sample(profile)
    mutate(value)
    with pytest.raises(ProcessingFault, match="invalid_metadata"):
        validate_result(value, profile, 1)


def test_required_field_is_checked_only_at_document_completion(profile):
    value = sample(profile)
    value["fields"]["titulo"] = {"value": None, "pages": []}
    assert validate_result(value, profile, 1, final=False)
    with pytest.raises(ProcessingFault, match="missing_required_metadata"):
        validate_result(value, profile, 1)


@pytest.mark.parametrize("text", ['{"a":1,"a":2}', '{"x":NaN}', '{"x":Infinity}', "[]"])
def test_ambiguous_or_nonfinite_json_is_rejected(text):
    with pytest.raises(ProcessingFault, match="invalid_metadata"):
        decode_result(text)


@pytest.mark.parametrize("key", ["codigo_documental", "../ruta", "BadKey"])
def test_profile_cannot_override_identity_or_paths(profile, key):
    definition = profile.model_dump()
    definition["fields"][0]["key"] = key
    with pytest.raises(ValidationError):
        Profile.model_validate(definition)


def test_empty_wrong_type_and_nonfinite_number_are_not_absent_values():
    profile = Profile.model_validate(
        {
            "name": "Numeric",
            "instructions": "Synthetic",
            "fields": [{"key": "quantity", "label": "Quantity", "type": "number"}],
        }
    )
    for value in ("", [], True, float("nan"), float("inf")):
        with pytest.raises(ProcessingFault):
            validate_result(
                {"fields": {"quantity": {"value": value, "pages": [1]}}, "warnings": []}, profile, 1
            )


def response(value, *, refusal=False):
    content = (
        [{"type": "refusal", "refusal": "synthetic refusal"}]
        if refusal
        else [
            {
                "type": "output_text",
                "text": json.dumps(value),
                "annotations": [],
            }
        ]
    )
    return {
        "id": "resp_synthetic",
        "object": "response",
        "created_at": 1,
        "model": "gpt-5.4-mini-2026-03-17",
        "status": "completed",
        "output": [
            {
                "id": "msg_synthetic",
                "type": "message",
                "role": "assistant",
                "status": "completed",
                "content": content,
            }
        ],
        "usage": {"input_tokens": 10, "output_tokens": 8, "total_tokens": 18},
    }


def test_openai_sends_inline_pdf_without_storage_tools_or_hidden_retries(
    ai_settings,
    profile,
    monkeypatch,
):
    requests = []
    from document_platform.infrastructure.ai import openai as adapter

    original = adapter.DefaultHttpxClient

    def client(**kwargs):
        assert isinstance(kwargs["verify"], ssl.SSLContext)
        assert kwargs["verify"].check_hostname
        assert kwargs["verify"].verify_mode == ssl.CERT_REQUIRED
        assert kwargs["follow_redirects"] is False and kwargs["trust_env"] is False
        return original(**kwargs)

    monkeypatch.setattr(adapter, "DefaultHttpxClient", client)

    def handle(request):
        requests.append(request)
        assert str(request.url) == "https://api.openai.com/v1/responses"
        body = json.loads(request.content)
        assert body["store"] is False and body["background"] is False
        assert body["service_tier"] == "default"
        assert "tools" not in body and "previous_response_id" not in body
        assert body["text"]["format"]["strict"] is True
        assert body["input"][0]["content"][0]["file_data"].startswith(
            "data:application/pdf;base64,"
        )
        return httpx2.Response(
            200, json=response(sample(profile)), headers={"x-request-id": "req_test"}
        )

    provider = OpenAIProvider(ai_settings, httpx2.MockTransport(handle))
    value = provider.analyze(profile, ai_settings.ai_model, 1, uuid4(), pdf=b"synthetic PDF only")
    assert value.data == sample(profile) and value.usage["input_tokens"] == 10
    assert value.request_id == "req_test" and len(requests) == 1


@pytest.mark.parametrize(
    ("status", "code", "cause"),
    [
        (401, "invalid_api_key", "provider_auth"),
        (403, "denied", "provider_auth"),
        (429, "insufficient_quota", "provider_quota"),
        (429, "rate_limit", "provider_transient"),
        (500, "server_error", "provider_transient"),
        (400, "context_length_exceeded", "provider_input_limit"),
        (404, "model_not_found", "provider_model"),
    ],
)
def test_provider_errors_are_bounded_and_redacted(
    ai_settings, profile, caplog, status, code, cause
):
    requests = []
    marker = "SYNTHETIC_DOCUMENT_AND_SECRET_MUST_NOT_BE_LOGGED"

    def handle(request):
        requests.append(request)
        return httpx2.Response(
            status,
            json={"error": {"message": marker, "type": code, "code": code}},
            headers={"retry-after": "99999"},
        )

    provider = OpenAIProvider(ai_settings, httpx2.MockTransport(handle))
    with pytest.raises(ProcessingFault) as caught:
        provider.analyze(profile, ai_settings.ai_model, 1, uuid4(), pdf=b"synthetic")
    assert str(caught.value) == cause and caught.value.delay <= 300
    assert len(requests) == 1 and marker not in caplog.text
    assert ai_settings.ai_api_key.get_secret_value() not in caplog.text


def test_read_timeout_is_unknown_and_refusal_is_explicit(ai_settings, profile):
    def timeout(request):
        raise httpx2.ReadTimeout("synthetic private diagnostics", request=request)

    with pytest.raises(ProcessingFault, match="provider_outcome_unknown"):
        OpenAIProvider(ai_settings, httpx2.MockTransport(timeout)).analyze(
            profile, ai_settings.ai_model, 1, uuid4(), pdf=b"synthetic"
        )
    transport = httpx2.MockTransport(
        lambda r: httpx2.Response(200, json=response(sample(profile), refusal=True))
    )
    with pytest.raises(ProcessingFault, match="provider_refused"):
        OpenAIProvider(ai_settings, transport).analyze(
            profile, ai_settings.ai_model, 1, uuid4(), pdf=b"synthetic"
        )
