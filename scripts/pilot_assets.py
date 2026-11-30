"""Prepare private pilot assets as the operator, preserving all existing operational secrets."""

import base64
import ctypes
import hashlib
import io
import ipaddress
import json
import os
import secrets
import subprocess
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
from dotenv.parser import parse_stream
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from document_platform.infrastructure.operator import operator
from document_platform.infrastructure.storage.intake import safe_parents
from scripts.prepare_rabbitmq_local import _credentials_match

PILOT_NAMES = (
    "APP_PILOT_DB_PASSWORD",
    "APP_PILOT_DB_ADMIN_PASSWORD",
    "APP_PILOT_BROKER_PASSWORD",
    "APP_PILOT_WORKER_BROKER_PASSWORD",
    "APP_PILOT_BOOTSTRAP_ADMIN_PASSWORD",
    "APP_PILOT_CHECKS_BROKER_PASSWORD",
    "APP_PILOT_CHECKS_WORKER_PASSWORD",
)
MODEL = "gpt-5.4-mini-2026-03-17"


def environment(root: Path) -> dict[str, str]:
    """Literal dotenv parsing; values are never printed or passed as command arguments."""
    safe_parents(root / ".env")
    with (root / ".env").open(encoding="utf-8-sig") as stream:
        items = list(parse_stream(stream))
    if any(item.error for item in items):
        raise ValueError("Invalid environment")
    keys = [item.key.casefold() for item in items if item.key]
    if len(keys) != len(set(keys)):
        raise ValueError("Duplicate environment key")
    return {item.key.upper(): item.value or "" for item in items if item.key}


def private_folder(path: Path) -> None:
    account = operator()
    safe_parents(path)
    existed = path.exists()
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    if os.name == "nt" and not existed:
        subprocess.run(
            [
                "icacls",
                str(path),
                "/inheritance:r",
                "/grant:r",
                f"{account}:(OI)(CI)(F)",
                "*S-1-5-18:(OI)(CI)(F)",
                "*S-1-5-32-544:(OI)(CI)(F)",
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )


def write_new(path: Path, content: bytes) -> None:
    safe_parents(path)
    with path.open("xb") as stream:
        stream.write(content)
        stream.flush()
        os.fsync(stream.fileno())


def broker_definitions(
    values: dict[str, str], previous: dict[str, Any] | None = None
) -> dict[str, Any]:
    users = []
    for name, key in (
        ("pilot_producer", "APP_PILOT_BROKER_PASSWORD"),
        ("pilot_worker", "APP_PILOT_WORKER_BROKER_PASSWORD"),
        ("pilot_checks_producer", "APP_PILOT_CHECKS_BROKER_PASSWORD"),
        ("pilot_checks_worker", "APP_PILOT_CHECKS_WORKER_PASSWORD"),
    ):
        password = values[key]
        if len(password) < 32:
            raise ValueError("Invalid pilot credential")
        salt = secrets.token_bytes(4)
        digest = base64.b64encode(salt + hashlib.sha256(salt + password.encode()).digest()).decode()
        if previous is not None:
            row = next((x for x in previous.get("users", []) if x["name"] == name), None)
            if row is None and name.startswith("pilot_checks_"):
                pass
            elif row is None or not _credentials_match(row["password_hash"], password):
                raise ValueError("Existing broker credential differs")
            if row is not None:
                digest = row["password_hash"]
        users.append(
            {
                "name": name,
                "password_hash": digest,
                "hashing_algorithm": "rabbit_password_hashing_sha256",
                "tags": [],
            }
        )
    producer = r"^document_platform[.](integration|tasks|processing|ingestion_test|failed)$"
    result: dict[str, Any] = {
        "users": users,
        "vhosts": [{"name": "document_platform_pilot"}, {"name": "document_platform_pilot_checks"}],
        "permissions": [
            {
                "user": "pilot_producer",
                "vhost": "document_platform_pilot",
                "configure": producer,
                "write": producer,
                "read": r"^document_platform[.](integration|tasks|ingestion_test)$",
            },
            {
                "user": "pilot_worker",
                "vhost": "document_platform_pilot",
                "configure": r"^document_platform[.](tasks|processing)$",
                "write": r"^document_platform[.](tasks|processing)$",
                "read": r"^document_platform[.](tasks|processing)$",
            },
        ],
    }
    test_queue = r"^document_platform[.](tasks|pilot_test_[a-f0-9]{32})$"
    checks_producer = (
        r"^document_platform[.](integration|tasks|processing|ingestion_test|failed|"
        r"pilot_test_[a-f0-9]{32})$"
    )
    result["permissions"].extend(
        [
            {
                "user": "pilot_checks_producer",
                "vhost": "document_platform_pilot_checks",
                "configure": checks_producer,
                "write": checks_producer,
                "read": r"^document_platform[.](integration|tasks|ingestion_test)$",
            },
            {
                "user": "pilot_checks_worker",
                "vhost": "document_platform_pilot_checks",
                "configure": test_queue,
                "write": test_queue,
                "read": test_queue,
            },
        ]
    )
    baseline = {
        "users": result["users"][:2],
        "vhosts": result["vhosts"][:1],
        "permissions": result["permissions"][:2],
    }
    if previous is not None and previous not in (result, baseline):
        raise ValueError("Unexpected existing broker policy")
    return result


def leaf_assets(root: Path, output: Path, *, renew: bool = False) -> None:
    """Issue strict X.509 leaves; explicit renewal keeps the CA, SANs and private keys."""
    ca_path = root / ".local/certs/ca.crt"
    ca = x509.load_pem_x509_certificate(ca_path.read_bytes())
    ca_key = serialization.load_pem_private_key((root / ".local/certs/ca.key").read_bytes(), None)
    if not isinstance(ca_key, ec.EllipticCurvePrivateKey):
        raise ValueError("Unexpected development CA key")

    def public(key: Any) -> bytes:
        return bytes(
            key.public_key().public_bytes(
                serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
            )
        )

    if public(ca_key) != public(ca):
        raise ValueError("CA identity mismatch")
    now = datetime.now(UTC)
    if not ca.not_valid_before_utc <= now < ca.not_valid_after_utc - timedelta(days=1):
        raise ValueError("Development CA needs explicit renewal")
    if not (output / "ca.crt").exists():
        write_new(output / "ca.crt", ca_path.read_bytes())
    elif (output / "ca.crt").read_bytes() != ca_path.read_bytes():
        raise ValueError("Existing pilot CA differs")
    for service, hostname in (
        ("api", "localhost"),
        ("postgres", "postgres-pilot"),
        ("rabbitmq", "rabbitmq-pilot"),
    ):
        folder = output / service
        private_folder(folder)
        cert, key_path = folder / "server.crt", folder / "server.key"
        if cert.exists() or key_path.exists():
            if not cert.exists() or not key_path.exists():
                raise ValueError("Partial pilot TLS assets; explicit repair required")
            previous = x509.load_pem_x509_certificate(cert.read_bytes())
            key = serialization.load_pem_private_key(key_path.read_bytes(), None)
            if not isinstance(key, ec.EllipticCurvePrivateKey):
                raise ValueError("Unexpected service key")
            previous.verify_directly_issued_by(ca)
            previous_names = previous.extensions.get_extension_for_class(
                x509.SubjectAlternativeName
            ).value
            if (
                hostname not in previous_names.get_values_for_type(x509.DNSName)
                or not previous.not_valid_before_utc <= now < previous.not_valid_after_utc
                or public(key) != public(previous)
            ):
                raise ValueError("Existing service identity differs")
            if not renew:
                previous.extensions.get_extension_for_class(x509.AuthorityKeyIdentifier)
                previous.extensions.get_extension_for_class(x509.SubjectKeyIdentifier)
                continue
        else:
            key = ec.generate_private_key(ec.SECP256R1())
        names = [
            x509.DNSName(hostname),
            x509.DNSName("localhost"),
            x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
        ]
        certificate = (
            x509.CertificateBuilder()
            .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, hostname)]))
            .issuer_name(ca.subject)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=5))
            .not_valid_after(min(now + timedelta(days=90), ca.not_valid_after_utc))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), False)
            .add_extension(
                x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), False
            )
            .add_extension(
                x509.KeyUsage(True, False, False, False, False, False, False, False, False),
                critical=True,
            )
            .add_extension(x509.SubjectAlternativeName(names), critical=False)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .sign(ca_key, hashes.SHA256())
        )
        if not key_path.exists():
            write_new(
                key_path,
                key.private_bytes(
                    serialization.Encoding.PEM,
                    serialization.PrivateFormat.PKCS8,
                    serialization.NoEncryption(),
                ),
            )
        content = certificate.public_bytes(serialization.Encoding.PEM)
        if cert.exists():
            archived = cert.with_name(
                "previous-" + hashlib.sha256(cert.read_bytes()).hexdigest() + ".crt"
            )
            if not archived.exists():
                write_new(archived, cert.read_bytes())
            stage = cert.with_name("renewal-" + secrets.token_hex(8) + ".crt")
            write_new(stage, content)
            os.replace(stage, cert)
        else:
            write_new(cert, content)


def synthetic_pdf(path: Path) -> None:
    """Generate one text page; no institutional information or external assets."""
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})}
    )
    lines = [
        "DOCUMENTO FICTICIO - PILOTO F008",
        "Guatemala, 26 de noviembre de 2026",
        "Remitente: Ana Ficticia",
        "Destinatario: Luis Ficticio",
        "Asunto: Presentacion de una biblioteca imaginaria",
        "Estimado Luis:",
        "Le presento una biblioteca completamente ficticia.",
        "Esta carta sirve para probar extraccion de metadatos.",
        "No contiene documentos ni datos institucionales.",
        "Atentamente, Ana Ficticia.",
    ]
    commands = ["BT /F1 12 Tf 60 730 Td 20 TL"]
    for index, line in enumerate(lines):
        escaped = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        commands.append(("T* " if index else "") + "(" + escaped + ") Tj")
    commands.append("ET")
    content = DecodedStreamObject()
    content.set_data("\n".join(commands).encode("ascii"))
    page[NameObject("/Contents")] = writer._add_object(content)
    buffer = io.BytesIO()
    writer.write(buffer)
    content_bytes = buffer.getvalue()
    if path.exists():
        if path.read_bytes() != content_bytes:
            raise ValueError("Only the unchanged generated synthetic fixture is allowed")
    else:
        write_new(path, content_bytes)


def copy_windows_dacl(source: Path, destination: Path) -> None:
    """Copy the existing DACL before writing; native Unicode APIs also support long paths."""
    api = ctypes.WinDLL("advapi32", use_last_error=True)
    size = ctypes.c_ulong()
    source_name = "\\\\?\\" + str(source.absolute())
    destination_name = "\\\\?\\" + str(destination.absolute())
    api.GetFileSecurityW(source_name, 4, None, 0, ctypes.byref(size))
    if not size.value:
        raise OSError("Cannot read environment protection")
    descriptor = ctypes.create_string_buffer(size.value)
    if not api.GetFileSecurityW(source_name, 4, descriptor, size.value, ctypes.byref(size)):
        raise OSError("Cannot read environment protection")
    control, revision = ctypes.c_ushort(), ctypes.c_ulong()
    if not api.GetSecurityDescriptorControl(
        descriptor, ctypes.byref(control), ctypes.byref(revision)
    ):
        raise OSError("Cannot read protection flags")
    flags = 4 | (0x80000000 if control.value & 0x1000 else 0x20000000)
    if not api.SetFileSecurityW(destination_name, flags, descriptor):
        raise OSError("Cannot preserve environment protection")


def replace_environment(path: Path, content: bytes, expected: bytes) -> None:
    """Atomic replacement with the original DACL/owner, applied before writing secrets."""
    descriptor, temporary = tempfile.mkstemp(prefix=".env.pilot-", dir=path.parent)
    os.close(descriptor)
    stage = Path(temporary)
    try:
        if os.name == "nt":
            copy_windows_dacl(path, stage)
        else:
            os.chmod(stage, path.stat().st_mode & 0o777)
        with stage.open("wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        if path.read_bytes() != expected:
            raise ValueError("Environment changed concurrently")
        os.replace(stage, path)
    finally:
        if stage.exists():
            stage.unlink()


def prepare(root: Path) -> dict[str, str]:
    operator()
    values = environment(root)
    additions = {key: secrets.token_urlsafe(48) for key in PILOT_NAMES if not values.get(key)}
    for key, value in {"APP_PILOT_ALLOW_PAID": "false", "APP_AI_API_KEY": ""}.items():
        if key not in values:
            additions[key] = value
    empty = {key for key in additions if key in values}
    if empty:
        path = root / ".env"
        expected = path.read_bytes()
        text = expected.decode("utf-8-sig")
        with path.open(encoding="utf-8-sig") as stream:
            for item in parse_stream(stream):
                if item.key and item.key.upper() in empty:
                    original = item.original.string
                    replacement = item.key + "='" + additions.pop(item.key.upper()) + "'\n"
                    text = text.replace(original, replacement, 1)
        replace_environment(path, text.encode("utf-8"), expected)
    if additions:
        with (root / ".env").open("a", encoding="utf-8", newline="\n") as stream:
            stream.write("\n# F008 isolated pilot; no billing or credits are modified.\n")
            for key, value in additions.items():
                stream.write(key + "='" + value + "'\n")
            stream.flush()
            os.fsync(stream.fileno())
    values = environment(root)
    for key in PILOT_NAMES:
        if len(values[key]) < 32 or any(c.isspace() for c in values[key]):
            raise ValueError("Invalid pilot credential")
    folder = root / ".local/pilot"
    private_folder(folder)
    for name in ("tls", "broker", "fixtures", "evidence"):
        private_folder(folder / name)
    leaf_assets(root, folder / "tls")
    definitions = folder / "broker/definitions.json"
    wanted = broker_definitions(
        values, json.loads(definitions.read_bytes()) if definitions.exists() else None
    )
    content = (json.dumps(wanted, indent=2) + "\n").encode()
    if not definitions.exists():
        write_new(definitions, content)
    elif json.loads(definitions.read_bytes()) != wanted:
        stage = definitions.with_suffix(".new")
        write_new(stage, content)
        os.replace(stage, definitions)
    fixture = folder / "fixtures/PILOT001.pdf"
    synthetic_pdf(fixture)
    manifest = folder / "fixtures/manifest.json"
    fixture_record = {
        "sha256": hashlib.sha256(fixture.read_bytes()).hexdigest(),
        "filename": "PILOT001.pdf",
        "synthetic": True,
    }
    if manifest.exists() and json.loads(manifest.read_bytes()) != fixture_record:
        raise ValueError("Pilot fixture manifest differs")
    if not manifest.exists():
        write_new(manifest, (json.dumps(fixture_record, indent=2) + "\n").encode())
    if not (folder / "approval.json").exists():
        write_new(folder / "approval.json", b'{"approved":false}\n')
    if not (folder / "compose.env").exists():
        write_new(folder / "compose.env", b"# Values arrive through the launcher environment.\n")
    return values
