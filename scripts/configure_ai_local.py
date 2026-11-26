"""Add missing AI settings to the private root .env; preserve values, owner and ACL."""

import os
from pathlib import Path

from dotenv.parser import parse_stream

from document_platform.config import Settings
from document_platform.infrastructure.operator import operator


def main() -> int:
    try:
        operator()
        path = Path(__file__).resolve().parents[1] / ".env"
        with path.open(encoding="utf-8") as stream:
            bindings = list(parse_stream(stream))
        if any(item.error for item in bindings):
            raise ValueError
        names = [item.key.casefold() for item in bindings if item.key]
        if len(names) != len(set(names)):
            raise ValueError
        defaults = {
            "APP_AI_ENABLED": "false",
            "APP_AI_PROVIDER": "openai",
            "APP_AI_MODEL": "gpt-5.4-mini-2026-03-17",
            "APP_AI_API_KEY": "",
        }
        missing = {key: value for key, value in defaults.items() if key.casefold() not in names}
        if missing:
            # Append to the existing private file: replacing it could discard its protected ACL.
            with path.open("a", encoding="utf-8", newline="\n") as stream:
                stream.write("\n# F005 - OpenAI (disabled until explicitly configured)\n")
                stream.write("".join(key + "=" + value + "\n" for key, value in missing.items()))
                stream.flush()
                os.fsync(stream.fileno())
        Settings()
        print(
            "AI setting names prepared; existing values, owner and ACL preserved; no inference run."
        )
        return 0
    except Exception:
        print("AI configuration could not be validated; no secret values printed.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
