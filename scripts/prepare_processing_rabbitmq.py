"""Stage F005 exact producer grants; preserve credentials and all existing broker resources."""

import argparse
import json
import os
from pathlib import Path
from typing import Any
from uuid import uuid4

from document_platform.config import Settings
from scripts.prepare_ingestion_rabbitmq import PROCESSING_CONFIGURE, READ, expanded_definitions
from scripts.prepare_rabbitmq_local import assert_operator


def processing_definitions(settings: Settings, existing: dict[str, Any]) -> dict[str, Any]:
    updated = expanded_definitions(settings, existing)
    updated["permissions"][0].update(
        configure=PROCESSING_CONFIGURE,
        write=PROCESSING_CONFIGURE,
        read=READ,
    )
    return updated


def main() -> int:
    argparse.ArgumentParser(description=__doc__).parse_args()
    try:
        assert_operator()
        path = Path(__file__).resolve().parents[1] / ".local/rabbitmq/definitions.json"
        existing = json.loads(path.read_text(encoding="utf-8"))
        wanted = processing_definitions(Settings(), existing)
        if wanted != existing:
            path.with_name("definitions.before-processing-" + uuid4().hex + ".json").write_bytes(
                path.read_bytes()
            )
            stage = path.with_name("definitions.write-" + uuid4().hex + ".json")
            stage.write_text(json.dumps(wanted, indent=2) + "\n", encoding="utf-8")
            os.replace(stage, path)
        print(
            "F005 producer grants staged; identities and queues preserved; consumption not granted."
        )
        return 0
    except Exception:
        print("F005 broker preparation unavailable; no raw configuration printed.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
