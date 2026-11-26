"""TLS health checks without raw errors or document content."""

import os
import ssl
import sys
from pathlib import Path

from document_platform.config import Settings
from document_platform.infrastructure.persistence.database import connect_database

try:
    if sys.argv[1] == "worker":
        os.kill(int(Path("/tmp/pilot-worker.pid").read_text()), 0)
    elif sys.argv[1] == "ingestion":
        with connect_database(Settings()) as connection:
            connection.execute("SELECT 1")
    else:
        from urllib.request import urlopen

        with urlopen(
            "https://localhost:9443/api/v1/ready",
            context=ssl.create_default_context(cafile="/run/pilot-ca/ca.crt"),
            timeout=5,
        ) as response:
            if response.status != 200:
                raise ValueError
except Exception:
    raise SystemExit(1) from None
