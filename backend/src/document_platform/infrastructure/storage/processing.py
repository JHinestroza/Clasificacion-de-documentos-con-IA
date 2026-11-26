"""Private artifacts and bounded PDF preparation; no overwrite or arbitrary host paths."""

import hashlib
import json
import os
import re
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import UUID, uuid4

from document_platform.application.processing.ports import Fragment
from document_platform.config import Settings
from document_platform.domain.processing.models import ProcessingFault, Record, decode_result
from document_platform.infrastructure.operator import operator
from document_platform.infrastructure.storage.intake import (
    IntakeStorage,
    fingerprint,
    publish_file,
    safe_parents,
)


class ProcessingStorage:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.intake = IntakeStorage(settings.storage_root)
        self.root = self.intake.root / ".artifacts"

    def _ensure(self) -> None:
        account = operator()
        safe_parents(self.root)
        if not self.root.exists():
            self.root.mkdir(parents=True, mode=0o700)
            if os.name == "nt":
                subprocess.run(
                    [
                        "icacls",
                        str(self.root),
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

    @contextmanager
    def worker_lock(self) -> Iterator[bool]:
        """OS lock complements SQL fencing if a database connection disappears."""
        self._ensure()
        path = self.root / "processing.lock"
        safe_parents(path)
        try:
            with path.open("xb") as stream:
                stream.write(b"0")
        except FileExistsError:
            pass
        with path.open("r+b") as stream:
            try:
                if os.name == "nt":
                    import msvcrt

                    msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)  # type: ignore[attr-defined]
            except OSError:
                yield False
                return
            try:
                yield True
            finally:
                stream.seek(0)
                if os.name == "nt":
                    import msvcrt

                    msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(stream.fileno(), fcntl.LOCK_UN)  # type: ignore[attr-defined]

    def prepare(self, relative: str, job_id: UUID, expected_sha: str, pages: int) -> list[Fragment]:
        self._ensure()
        destination = self.root / str(job_id) / str(uuid4())
        safe_parents(destination)
        destination.mkdir(parents=True, mode=0o700)
        settings = self.settings
        try:
            with self.intake.read_guard(relative):
                if self.intake.inspect(relative)[1] != expected_sha:
                    raise ProcessingFault("changed")
                result = subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        "-m",
                        "document_platform.processing_probe",
                        str(self.intake.path(relative)),
                        str(destination),
                        str(settings.intake_parser_seconds),
                        str(settings.intake_parser_memory_mb),
                        str(pages),
                        str(settings.ai_fragment_pages),
                        str(settings.ai_fragment_bytes),
                        str(settings.ai_max_fragments),
                    ],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    timeout=settings.intake_parser_seconds,
                    check=False,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                if self.intake.inspect(relative)[1] != expected_sha:
                    raise ProcessingFault("changed")
            if result.returncode or len(result.stdout) > 64000:
                raise ProcessingFault("parser_limit")
            value = json.loads(result.stdout)
            if "reason" in value:
                raise ProcessingFault(value["reason"])
            rows = value["fragments"]
            if not isinstance(rows, list) or not 1 <= len(rows) <= settings.ai_max_fragments:
                raise ValueError
            fragments = []
            expected = 1
            for index, row in enumerate(rows, 1):
                if (
                    row["name"] != f"{index:04d}.pdf"
                    or type(row["first"]) is not int
                    or (
                        type(row["last"]) is not int
                        or row["first"] != expected
                        or not expected <= row["last"] <= pages
                    )
                ):
                    raise ValueError
                path = destination / row["name"]
                safe_parents(path)
                if fingerprint(path)["size"] > settings.ai_fragment_bytes:
                    raise ValueError
                with path.open("rb") as stream:
                    sha = hashlib.file_digest(stream, "sha256").hexdigest()
                if sha != row["sha256"]:
                    raise ValueError
                fragments.append(Fragment(expected, row["last"], path, sha))
                expected = row["last"] + 1
            if expected != pages + 1:
                raise ValueError
            return fragments
        except subprocess.TimeoutExpired:
            raise ProcessingFault("parser_limit") from None
        except (OSError, ValueError, KeyError, TypeError):
            raise ProcessingFault("invalid_pdf") from None

    def save_artifact(self, job_id: UUID, call_id: UUID, value: Record) -> tuple[str, str]:
        self._ensure()
        relative = f"{job_id}/{call_id}.json"
        destination = self._path(relative)
        destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        content = json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8")
        if len(content) > 1_000_000:
            raise ProcessingFault("invalid_metadata")
        stage = destination.with_name(uuid4().hex + ".part")
        with stage.open("xb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        publish_file(stage, destination)
        return relative, hashlib.sha256(content).hexdigest()

    def _path(self, relative: str) -> Path:
        parts = relative.split("/")
        if (
            len(parts) != 2
            or not re.fullmatch(r"[a-f0-9-]{36}", parts[0])
            or not re.fullmatch(r"[a-f0-9-]{36}\.json", parts[1])
        ):
            raise ProcessingFault("unsafe_path")
        UUID(parts[0])
        UUID(parts[1][:-5])
        path = self.root.joinpath(*parts)
        safe_parents(path)
        return path

    def load_artifact(self, relative: str, expected_sha: str) -> Record:
        path = self._path(relative)
        if fingerprint(path)["size"] > 1_000_000:
            raise ProcessingFault("invalid_metadata")
        content = path.read_bytes()
        if hashlib.sha256(content).hexdigest() != expected_sha:
            raise ProcessingFault("changed")
        return decode_result(content.decode("utf-8"))
