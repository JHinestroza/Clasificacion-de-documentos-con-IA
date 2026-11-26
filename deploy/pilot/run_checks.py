"""Non-paid Linux checks in a dedicated vhost and unique synthetic databases."""

import subprocess
import sys
from datetime import UTC, datetime

run = "/opt/app/.local/check-" + datetime.now(UTC).strftime("%Y%m%d%H%M%S%f")
raise SystemExit(
    subprocess.call(
        [
            sys.executable,
            "-B",
            "-m",
            "pytest",
            "-c",
            "backend/pyproject.toml",
            "backend/tests",
            "tests",
            "-q",
            "-x",
            "-W",
            "error",
            "-p",
            "no:cacheprovider",
            "--basetemp",
            run,
        ]
    )
)
