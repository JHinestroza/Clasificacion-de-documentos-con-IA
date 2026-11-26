"""Synthetic processing contracts; prevent accidental external network use."""

import os
import socket

import pytest
from pydantic import SecretStr

from document_platform.domain.processing.models import Profile


@pytest.fixture(autouse=True)
def deny_external_network(monkeypatch):
    original = socket.create_connection
    allowed = {"localhost", "127.0.0.1", "::1"}
    if (
        os.environ.get("RUN_LINUX_WORKER") == "1"
        and os.environ.get("APP_BROKER_VHOST") == "document_platform_pilot_checks"
    ):
        allowed.update({"postgres-pilot", "rabbitmq-pilot"})

    def connect(address, *args, **kwargs):
        if address[0] not in allowed:
            raise AssertionError("External network is prohibited in processing tests")
        return original(address, *args, **kwargs)

    monkeypatch.setattr(socket, "create_connection", connect)


@pytest.fixture
def profile():
    return Profile.model_validate(
        {
            "name": "Perfil sintético",
            "instructions": "Extraer exclusivamente información del PDF ficticio.",
            "fields": [
                {"key": "titulo", "label": "Título", "type": "string", "required": True},
                {"key": "fecha", "label": "Fecha", "type": "date"},
                {"key": "personas", "label": "Personas", "type": "string_list"},
            ],
        }
    )


@pytest.fixture
def ai_settings(settings):
    return settings.model_copy(
        update={
            "ai_enabled": True,
            "ai_api_key": SecretStr("sk-synthetic-not-a-real-key-2026"),
        }
    )


def sample(profile, pages=1):
    fields = {}
    for field in profile.fields:
        value = {
            "titulo": "Reunión sintética de prueba",
            "fecha": "2020-01-02",
            "personas": ["Persona ficticia"],
        }.get(field.key)
        fields[field.key] = {"value": value, "pages": [pages] if value is not None else []}
    return {"fields": fields, "warnings": []}
