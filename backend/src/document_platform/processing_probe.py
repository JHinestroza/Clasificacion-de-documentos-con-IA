"""Child-only PDF segmentation; stdout is bounded technical JSON, never document text."""

import hashlib
import io
import json
import sys
from pathlib import Path

from document_platform.pdf_probe import arm_deadline, memory_limit


def main() -> int:
    result: dict[str, object]
    try:
        source, destination = Path(sys.argv[1]), Path(sys.argv[2])
        seconds, memory, pages, per_part, max_bytes, max_parts = map(int, sys.argv[3:])
        arm_deadline(seconds)
        memory_limit(memory, seconds)
        from pypdf import PdfReader, PdfWriter

        if pages > per_part * max_parts:
            raise ValueError("provider_input_limit")
        rows: list[dict[str, object]] = []
        with source.open("rb") as stream:
            reader = PdfReader(stream, strict=True)
            if reader.is_encrypted or len(reader.pages) != pages:
                raise ValueError("invalid_pdf")
            first = 0
            while first < pages:
                if len(rows) >= max_parts:
                    raise ValueError("provider_input_limit")
                last = min(pages, first + per_part)
                while True:
                    writer = PdfWriter()
                    for index in range(first, last):
                        writer.add_page(reader.pages[index])
                    output = io.BytesIO()
                    writer.write(output)
                    data = output.getvalue()
                    if len(data) <= max_bytes:
                        break
                    if last - first == 1:
                        raise ValueError("provider_input_limit")
                    last = first + max(1, (last - first) // 2)
                name = f"{len(rows) + 1:04d}.pdf"
                with (destination / name).open("xb") as target:
                    target.write(data)
                rows.append(
                    {
                        "first": first + 1,
                        "last": last,
                        "name": name,
                        "sha256": hashlib.sha256(data).hexdigest(),
                    }
                )
                first = last
        result = {"fragments": rows}
    except (MemoryError, RuntimeError):
        result = {"reason": "parser_limit"}
    except ValueError as error:
        result = {
            "reason": str(error)
            if str(error) in {"provider_input_limit", "invalid_pdf"}
            else "invalid_pdf"
        }
    except Exception:
        result = {"reason": "invalid_pdf"}
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
