"""Operate the isolated pilot; monetary actions require explicit per-document confirmation."""

import argparse
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import quote
from uuid import uuid4

from document_platform.infrastructure.ai.pilot import PILOT_CODES, PaymentApproval, read_approval
from document_platform.infrastructure.operator import operator
from scripts.pilot_assets import MODEL, PILOT_NAMES, environment, leaf_assets, prepare, write_new

ROOT = Path(__file__).resolve().parents[1]


def docker_binary() -> str:
    path = shutil.which("docker")
    candidates = [Path(path)] if path else []
    candidates += [
        Path("C:/Program Files/Docker/Docker/resources/bin/docker.exe"),
        Path(os.environ.get("LOCALAPPDATA", "."))
        / "Programs/DockerDesktop/resources/bin/docker.exe",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    raise RuntimeError("Docker Desktop with a Linux engine is required")


def child_environment(values: dict[str, str], *, paid: bool = False) -> dict[str, str]:
    """Only Compose references can reach a container; never forward the complete root dotenv."""
    result = {k: v for k, v in os.environ.items() if not k.startswith("APP_")}
    result.update({name: values[name] for name in PILOT_NAMES})
    result["APP_AI_MODEL"] = values.get("APP_AI_MODEL", MODEL)
    result["APP_PILOT_ALLOW_PAID"] = "true" if paid else "false"
    if paid:
        key = values.get("APP_AI_API_KEY", "")
        if not key or any(c.isspace() for c in key):
            raise ValueError("Configure the prepaid API key locally first")
        result["APP_AI_API_KEY"] = key
    return result


def compose(
    args: list[str],
    values: dict[str, str],
    *,
    paid: bool = False,
    capture: bool = False,
) -> str:
    binary = docker_binary()
    engine = subprocess.run(
        [binary, "info", "--format", "{{.OSType}}"],
        env=child_environment(values),
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        check=False,
        timeout=30,
    )
    if engine.returncode or engine.stdout.strip() != "linux":
        raise RuntimeError("Start Docker Desktop with the Linux container engine")
    command = [
        binary,
        "compose",
        "--project-name",
        "document-platform-pilot",
        "--env-file",
        str(ROOT / ".local/pilot/compose.env"),
        "-f",
        str(ROOT / "docker-compose.pilot.yml"),
        *args,
    ]
    result = subprocess.run(
        command,
        cwd=ROOT,
        env=child_environment(values, paid=paid),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    output = result.stdout
    # Failed tool output can contain credentials; sanitize both raw and URL-encoded forms.
    for key, value in values.items():
        if value and ("PASSWORD" in key or key.endswith("API_KEY")):
            output = output.replace(value, "[redacted]").replace(
                quote(value, safe=""), "[redacted]"
            )
    if result.returncode:
        if not capture:
            print(output[-3000:])
        raise RuntimeError("Pilot Docker command failed; protected state preserved")
    if not capture:
        print(output[-5000:])
    return output


def job_description(values: dict[str, str], code: str = "PILOT001") -> dict[str, Any]:
    if code not in PILOT_CODES:
        raise ValueError("Unsupported synthetic pilot code")
    result = compose(
        [
            "exec",
            "-T",
            "api",
            "python",
            "-B",
            "-m",
            "document_platform.pilot_cli",
            "describe",
            "--code",
            code,
        ],
        values,
        capture=True,
    )
    value = json.loads(result)
    if not isinstance(value, dict):
        raise ValueError("Invalid pilot descriptor")
    return value


def approve(
    values: dict[str, str], budget: str, reason: str, confirmed: bool, code: str = "PILOT001"
) -> None:
    if not confirmed:
        raise ValueError("Explicit --confirm-paid-consumption is required")
    row = job_description(values, code)
    expected_sha = hashlib.sha256(
        (ROOT / ".local/pilot/fixtures/PILOT001.pdf").read_bytes()
    ).hexdigest()
    if (
        row["code"] != code
        or row["pages"] != 1
        or row["state"] != "queued"
        or row["sha256"] != expected_sha
        or row["calls"] != 0
    ):
        raise ValueError("Only the queued one-page synthetic pilot is eligible")
    approval = PaymentApproval(
        approved=True,
        job_id=row["job_id"],
        document_sha256=row["sha256"],
        profile_id=row["profile_id"],
        model=row["model"],
        budget_usd=budget,
        expires_at=(datetime.now(UTC) + timedelta(hours=1)).isoformat(),
        approved_by=operator(),
        reason=reason,
    )
    target = ROOT / ".local/pilot/approval.json"
    stage = target.with_name("approval-" + uuid4().hex + ".json")
    write_new(stage, approval.model_dump_json(indent=2).encode())
    os.replace(stage, target)
    print(
        "Explicit allowance recorded for one PDF and one request; no credits purchased or consumed."
    )


def main() -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command",
        choices=(
            "prepare",
            "build",
            "renew-tls",
            "up",
            "status",
            "describe",
            "approve",
            "start-paid",
            "stop-paid",
            "stop",
            "verify",
        ),
    )
    parser.add_argument("--code", choices=PILOT_CODES, default="PILOT001")
    parser.add_argument("--budget-usd", default="5")
    parser.add_argument("--reason", default="")
    parser.add_argument("--confirm-paid-consumption", action="store_true")
    args = parser.parse_args()
    try:
        operator()
        if args.command == "prepare":
            prepare(ROOT)
            print("Pilot assets ready under Usuario; key/billing unchanged and paid mode locked.")
            return 0
        values = environment(ROOT)
        if args.command == "build":
            compose(["build", "api"], values)
        elif args.command == "renew-tls":
            compose(["--profile", "paid", "stop"], values)
            leaf_assets(ROOT, ROOT / ".local/pilot/tls", renew=True)
            compose(
                [
                    "run",
                    "--rm",
                    "--no-deps",
                    "tls-init",
                    "python",
                    "-B",
                    "deploy/pilot/tls_init.py",
                    "--renew-certificates",
                ],
                values,
            )
            print("Leaf certificates renewed; CA and private keys unchanged. Run up to restart.")
        elif args.command == "up":
            compose(["run", "--rm", "--no-deps", "tls-init"], values)
            compose(["up", "-d", "--wait", "postgres-pilot", "rabbitmq-pilot"], values)
            compose(["run", "--rm", "admin"], values)
            compose(["up", "-d", "--wait", "api", "ingestion"], values)
            print("Pilot portal: https://localhost:9443/ ; no paid worker started.")
        elif args.command == "status":
            compose(["ps", "--all"], values)
        elif args.command == "describe":
            print(json.dumps(job_description(values, args.code), indent=2))
        elif args.command == "approve":
            approve(values, args.budget_usd, args.reason, args.confirm_paid_consumption, args.code)
        elif args.command == "start-paid":
            approval = read_approval(ROOT / ".local/pilot/approval.json")
            row = job_description(values, args.code)
            if approval.job_id != row["job_id"] or approval.document_sha256 != row["sha256"]:
                raise ValueError("Pilot selection changed; fresh approval required")
            compose(
                [
                    "--profile",
                    "paid",
                    "up",
                    "-d",
                    "--wait",
                    "--force-recreate",
                    "worker",
                ],
                values,
                paid=True,
            )
        elif args.command == "stop-paid":
            compose(["--profile", "paid", "stop", "worker"], values)
        elif args.command == "stop":
            compose(["--profile", "paid", "stop"], values)
        else:
            compose(["--profile", "checks", "build", "checks"], values)
            compose(["--profile", "checks", "run", "--rm", "checks"], values)
    except Exception:
        if args.command == "start-paid":
            print("Pilot outcome unconfirmed; check saved history before another paid attempt.")
        else:
            print("Pilot action unavailable; private diagnostics were not printed.")
        print("This tool never adds funds or changes billing.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
