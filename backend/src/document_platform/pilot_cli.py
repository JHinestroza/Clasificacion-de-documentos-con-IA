"""Commands restricted to the isolated pilot; no command makes an OpenAI call."""

import argparse
import json
from contextlib import suppress
from pathlib import Path
from typing import Any

from document_platform.config import BootstrapSettings, DatabaseAdminSettings, Settings
from document_platform.domain.identity.models import ConflictError
from document_platform.domain.processing.defaults import initial_profile
from document_platform.identity_admin import initialize_database
from document_platform.identity_runtime import build_identity_service
from document_platform.infrastructure.ai.pilot import PILOT_CODES
from document_platform.infrastructure.persistence.database import connect_database
from document_platform.infrastructure.storage.intake import IntakeStorage
from document_platform.ingestion_runtime import build_ingestion_service
from document_platform.processing_runtime import build_processing_service


def describe(settings: Settings, code: str = "PILOT001") -> dict[str, Any]:
    if code not in PILOT_CODES:
        raise ValueError("Unsupported synthetic pilot code")
    with connect_database(settings) as connection:
        rows = connection.execute(
            """SELECT j.id AS job_id,d.id AS document_id,d.sha256,d.code,d.pages,
            COALESCE(e.state,j.state) AS state,COALESCE(e.model,%s) AS model,
            COALESCE(e.profile_id,a.profile_id) AS profile_id,p.version AS profile_version,
            (SELECT count(*) FROM processing.provider_calls c WHERE c.job_id=j.id) AS calls
            FROM ingestion.jobs j
            JOIN ingestion.documents d ON d.id=j.document_id
            LEFT JOIN processing.executions e ON e.job_id=j.id
            JOIN processing.assignments a ON a.fonds_id=d.fonds_id
            JOIN processing.profiles p ON p.id=COALESCE(e.profile_id,a.profile_id)
            WHERE d.code=%s ORDER BY j.attempt DESC LIMIT 1""",
            (settings.ai_model, code),
        ).fetchone()
    if rows is None:
        raise ValueError("Pilot document is not admitted yet")
    return dict(rows)


def bootstrap() -> None:
    admin_settings = DatabaseAdminSettings()
    if (
        admin_settings.deployment != "pilot"
        or admin_settings.db_host != "postgres-pilot"
        or admin_settings.broker_vhost != "document_platform_pilot"
    ):
        raise ValueError("Pilot environment required")
    initialize_database(admin_settings)
    settings = BootstrapSettings()
    identity = build_identity_service(settings)
    with suppress(ConflictError):
        identity.bootstrap_superuser(
            settings.bootstrap_admin_username, settings.bootstrap_admin_password.get_secret_value()
        )
    login = identity.login(
        settings.bootstrap_admin_username, settings.bootstrap_admin_password.get_secret_value()
    )
    try:
        intake = build_ingestion_service(settings, identity)
        fonds = next((f for f in intake.fonds(login.token) if f["storage_key"] == "UFM"), None)
        if fonds is None:
            fonds = intake.create_fonds(login.token, login.csrf_token, "UFM", "UFM")
        processing = build_processing_service(settings, identity)
        if not processing.profiles(login.token, fonds["id"]):
            processing.save_profile(
                login.token,
                login.csrf_token,
                fonds["id"],
                initial_profile().model_dump(),
                "Perfil del piloto con un documento exclusivamente ficticio",
            )
        storage = IntakeStorage(settings.storage_root)
        target = storage.path("UFM/incoming/PILOT001.pdf")
        source = Path("/fixtures/PILOT001.pdf")
        manifest = json.loads(Path("/fixtures/manifest.json").read_bytes())
        import hashlib

        if (
            not manifest.get("synthetic")
            or hashlib.sha256(source.read_bytes()).hexdigest() != manifest["sha256"]
        ):
            raise ValueError("Unrecognized synthetic pilot fixture")
        with connect_database(settings) as connection:
            exists = connection.execute(
                "SELECT id FROM ingestion.documents WHERE code='PILOT001'"
            ).fetchone()
        if not target.exists() and exists is None:
            with target.open("xb") as stream:
                stream.write(source.read_bytes())
        print("Pilot initialized; synthetic PDF ready in UFM incoming; no AI consumed.")
    finally:
        identity.logout(login.token, login.csrf_token)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("bootstrap", "describe"))
    parser.add_argument("--code", choices=PILOT_CODES, default="PILOT001")
    args = parser.parse_args()
    try:
        settings = Settings()
        if settings.deployment != "pilot":
            raise ValueError("Pilot environment required")
        if args.command == "bootstrap":
            bootstrap()
        else:
            print(json.dumps(describe(settings, args.code), default=str))
    except Exception:
        print("pilot_command_unavailable; no private diagnostics printed.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
