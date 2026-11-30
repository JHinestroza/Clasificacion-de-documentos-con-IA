"""A funded key never bypasses a current document-bound operator approval."""

import json
from contextlib import contextmanager, suppress
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from pypdf import PdfReader

from document_platform.domain.processing.models import ProcessingFault
from document_platform.infrastructure.ai.pilot import PILOT_MODEL, ApprovedPilotProvider
from document_platform.pilot_worker import main as worker_main
from scripts.bootstrap_local import bootstrap
from scripts.pilot import child_environment
from scripts.pilot_assets import PILOT_NAMES, broker_definitions, environment, prepare

from .conftest import sample


@pytest.fixture
def allowance(tmp_path, ai_settings):
    job, profile_id, call_id = uuid4(), uuid4(), uuid4()
    record = {
        "approved": True,
        "job_id": str(job),
        "profile_id": str(profile_id),
        "document_sha256": "a" * 64,
        "model": PILOT_MODEL,
        "budget_usd": "5",
        "expires_at": (datetime.now(UTC) + timedelta(minutes=30)).isoformat(),
        "approved_by": "Synthetic operator",
        "reason": "Synthetic approval; no payment",
        "price_reviewed_on": datetime.now(UTC).date().isoformat(),
    }
    path = tmp_path / "approval.json"
    path.write_text(json.dumps(record), encoding="utf-8")
    settings = ai_settings.model_copy(
        update={
            "deployment": "pilot",
            "db_host": "postgres-pilot",
            "broker_vhost": "document_platform_pilot",
            "pilot_allow_paid": True,
            "pilot_approval_file": path,
            "ai_max_calls": 1,
            "ai_max_fragments": 1,
            "ai_max_output_tokens": 4096,
        }
    )
    context = {
        "job_id": job,
        "profile_id": profile_id,
        "sha256": "a" * 64,
        "model": PILOT_MODEL,
        "state": "sent",
        "pages": 1,
        "calls": 1,
        "pilot_calls": 1,
    }

    @contextmanager
    def uow():
        yield SimpleNamespace(call_context=lambda value: context if value == call_id else None)

    return SimpleNamespace(
        record=record,
        path=path,
        settings=settings,
        context=context,
        uow=uow,
        delegate=Mock(),
        call_id=call_id,
    )


def invoke(a, profile):
    return ApprovedPilotProvider(a.settings, a.uow, a.delegate).analyze(
        profile, PILOT_MODEL, 1, a.call_id, pdf=b"synthetic PDF"
    )


def test_exact_approved_request_reaches_only_the_injected_provider(allowance, profile):
    a = allowance
    a.delegate.analyze.return_value = sample(profile)
    assert invoke(a, profile) == sample(profile)
    assert a.delegate.analyze.call_count == 1


@pytest.mark.parametrize(
    "change",
    [
        {"approved": False},
        {"job_id": str(uuid4())},
        {"profile_id": str(uuid4())},
        {"document_sha256": "b" * 64},
        {"model": "unapproved-model"},
        {"budget_usd": "6"},
        {"budget_usd": "0"},
        {"budget_usd": "NaN"},
        {"max_calls": 2},
        {"reservation_usd": "0.01"},
        {"expires_at": "2000-01-01T00:00:00+00:00"},
        {"expires_at": "2099-01-01T00:00:00+00:00"},
        {"price_reviewed_on": "2000-01-01"},
    ],
)
def test_invalid_or_stale_approval_never_calls_provider(allowance, profile, change):
    a = allowance
    a.path.write_text(json.dumps(a.record | change), encoding="utf-8")
    with pytest.raises(ProcessingFault, match="financial_approval_required"):
        invoke(a, profile)
    a.delegate.analyze.assert_not_called()


@pytest.mark.parametrize(
    "change",
    [
        {"calls": 2},
        {"pilot_calls": 6},
        {"sha256": "c" * 64},
        {"pages": 2},
        {"state": "completed"},
    ],
)
def test_ledger_prevents_replay_budget_exhaustion_and_changed_input(allowance, profile, change):
    a = allowance
    a.context.update(change)
    with pytest.raises(ProcessingFault, match="financial_approval_required"):
        invoke(a, profile)
    a.delegate.analyze.assert_not_called()


@pytest.mark.parametrize("budget,permitted", [("1", False), ("2", True)])
def test_comparison_keeps_the_first_reservation_in_the_total(allowance, profile, budget, permitted):
    a = allowance
    a.context["pilot_calls"] = 2
    a.path.write_text(json.dumps(a.record | {"budget_usd": budget}), encoding="utf-8")
    if permitted:
        invoke(a, profile)
        a.delegate.analyze.assert_called_once()
    else:
        with pytest.raises(ProcessingFault, match="financial_approval_required"):
            invoke(a, profile)
        a.delegate.analyze.assert_not_called()


def test_funded_key_and_approval_still_need_explicit_live_mode(allowance, profile, monkeypatch):
    a = allowance
    a.settings = a.settings.model_copy(update={"pilot_allow_paid": False})
    with pytest.raises(ProcessingFault, match="financial_approval_required"):
        invoke(a, profile)
    a.delegate.analyze.assert_not_called()
    monkeypatch.setattr("document_platform.pilot_worker.Settings", lambda: a.settings)
    worker = Mock()
    monkeypatch.setattr("document_platform.pilot_worker.create_celery", worker)
    with pytest.raises(SystemExit, match="Pilot locked"):
        worker_main()
    worker.assert_not_called()


def test_cli_reports_unicode_docker_output_even_with_a_legacy_console():
    import os
    import subprocess
    import sys

    env = {key: value for key, value in os.environ.items() if not key.startswith("APP_")}
    env["PYTHONIOENCODING"] = "cp1252"
    code = (
        "import sys; from pathlib import Path; import scripts.pilot as p; "
        "sys.argv=['pilot','status']; p.operator=lambda:'synthetic'; "
        "p.environment=lambda root:{}; "
        "p.compose=lambda *a,**k:print('Build \\u2713'); "
        "raise SystemExit(p.main())"
    )
    result = subprocess.run([sys.executable, "-B", "-c", code], env=env, capture_output=True)
    assert result.returncode == 0
    assert result.stdout.decode("utf-8").splitlines() == ["Build \u2713"]


def test_launcher_excludes_operational_credentials_and_key_until_paid_mode(monkeypatch):
    values = {name: "synthetic-" + name + "x" * 40 for name in PILOT_NAMES}
    values |= {"APP_AI_API_KEY": "sk-synthetic-prepaid", "APP_DB_ADMIN_PASSWORD": "private-main"}
    monkeypatch.setenv("APP_DB_ADMIN_PASSWORD", "inherited-private-main")
    safe = child_environment(values)
    assert "APP_AI_API_KEY" not in safe and "APP_DB_ADMIN_PASSWORD" not in safe
    assert safe["APP_PILOT_ALLOW_PAID"] == "false"
    live = child_environment(values, paid=True)
    assert live["APP_AI_API_KEY"] == "sk-synthetic-prepaid"
    assert "APP_DB_ADMIN_PASSWORD" not in live


def test_assets_are_idempotent_and_keep_literal_operational_values(tmp_path):
    bootstrap(tmp_path / ".local")
    env = tmp_path / ".env"
    with env.open("a", encoding="utf-8") as stream:
        stream.write("\n# Preserved value\nCUSTOM_LITERAL='value-" + "$" + "{NO_EXPANSION}'\n")
    original = environment(tmp_path)
    values = prepare(tmp_path)
    assert all(values[key] == value for key, value in original.items() if key not in PILOT_NAMES)
    assert "# Preserved value" in env.read_text(encoding="utf-8")
    assets = {
        str(p.relative_to(tmp_path)): p.read_bytes()
        for p in (tmp_path / ".local/pilot").rglob("*")
        if p.is_file()
    }
    assert not json.loads((tmp_path / ".local/pilot/approval.json").read_bytes())["approved"]
    reader = PdfReader(tmp_path / ".local/pilot/fixtures/PILOT001.pdf")
    assert len(reader.pages) == 1 and "DOCUMENTO FICTICIO" in reader.pages[0].extract_text()
    assert prepare(tmp_path) == values
    assert all((tmp_path / path).read_bytes() == data for path, data in assets.items())


def test_explicit_leaf_renewal_preserves_keys_and_passes_strict_tls(tmp_path):
    import hashlib
    import ssl

    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization

    from scripts.pilot_assets import leaf_assets

    bootstrap(tmp_path / ".local")
    prepare(tmp_path)
    folder = tmp_path / ".local/pilot/tls"
    ca_key = serialization.load_pem_private_key(
        (tmp_path / ".local/certs/ca.key").read_bytes(), None
    )
    api_cert = folder / "api/server.crt"
    original = x509.load_pem_x509_certificate(api_cert.read_bytes())
    legacy = (
        x509.CertificateBuilder()
        .subject_name(original.subject)
        .issuer_name(original.issuer)
        .public_key(original.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(original.not_valid_before_utc)
        .not_valid_after(original.not_valid_after_utc)
    )
    for extension in original.extensions:
        if not isinstance(extension.value, x509.AuthorityKeyIdentifier | x509.SubjectKeyIdentifier):
            legacy = legacy.add_extension(extension.value, extension.critical)
    api_cert.write_bytes(
        legacy.sign(ca_key, hashes.SHA256()).public_bytes(serialization.Encoding.PEM)
    )
    preserved = {
        path: path.read_bytes()
        for path in [
            tmp_path / ".local/certs/ca.key",
            tmp_path / ".local/certs/ca.crt",
            folder / "ca.crt",
            *(folder / name / "server.key" for name in ("api", "postgres", "rabbitmq")),
        ]
    }
    previous = {
        name: (folder / name / "server.crt").read_bytes()
        for name in ("api", "postgres", "rabbitmq")
    }
    with pytest.raises(x509.ExtensionNotFound):
        leaf_assets(tmp_path, folder)
    leaf_assets(tmp_path, folder, renew=True)
    assert all(path.read_bytes() == content for path, content in preserved.items())
    for name, hostname in (
        ("api", "localhost"),
        ("postgres", "postgres-pilot"),
        ("rabbitmq", "rabbitmq-pilot"),
    ):
        backup = folder / name / ("previous-" + hashlib.sha256(previous[name]).hexdigest() + ".crt")
        assert backup.read_bytes() == previous[name]
        client_ctx = ssl.create_default_context(cafile=str(folder / "ca.crt"))
        assert client_ctx.verify_flags & ssl.VERIFY_X509_STRICT
        server_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        server_ctx.load_cert_chain(
            str(folder / name / "server.crt"), str(folder / name / "server.key")
        )
        client_in, client_out, server_in, server_out = (ssl.MemoryBIO() for _ in range(4))
        client = client_ctx.wrap_bio(
            client_in, client_out, server_side=False, server_hostname=hostname
        )
        server = server_ctx.wrap_bio(server_in, server_out, server_side=True)
        for _ in range(10):
            for connection in (client, server):
                with suppress(ssl.SSLWantReadError):
                    connection.do_handshake()
            if data := client_out.read():
                server_in.write(data)
            if data := server_out.read():
                client_in.write(data)
            if client.version() and server.version():
                break
        assert client.version() in {"TLSv1.2", "TLSv1.3"}
        assert server.version() == client.version()


def test_producer_and_worker_are_separate_without_admin_tags():
    values = {name: "synthetic-" + name + "x" * 40 for name in PILOT_NAMES}
    before = broker_definitions(values)
    assert all(user["tags"] == [] for user in before["users"])
    assert "processing" not in before["permissions"][0]["read"]
    assert "failed" not in before["permissions"][1]["read"]
    assert broker_definitions(values, before) == before
    before["permissions"][0]["read"] = ".*"
    with pytest.raises(ValueError):
        broker_definitions(values, before)
