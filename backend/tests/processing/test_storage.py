"""Verify bounded splitting and private artifact integrity with generated PDFs."""

from uuid import uuid4

import pytest
from pypdf import PdfWriter

from document_platform.domain.processing.models import ProcessingFault
from document_platform.infrastructure.storage.intake import IntakeStorage
from document_platform.infrastructure.storage.processing import ProcessingStorage


def prepare(settings, tmp_path, pages=3):
    settings = settings.model_copy(
        update={"storage_root": tmp_path / "documents", "ai_fragment_pages": 2}
    )
    intake = IntakeStorage(settings.storage_root)
    intake.ensure("UFM")
    source = "UFM/incoming/CAB01.pdf"
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=100, height=100)
    with intake.path(source).open("wb") as stream:
        writer.write(stream)
    return settings, intake, source


def test_split_covers_all_pages_and_preserves_original(settings, tmp_path):
    settings, intake, source = prepare(settings, tmp_path)
    original = intake.path(source).read_bytes()
    sha = intake.inspect(source)[1]
    artifacts = ProcessingStorage(settings)
    parts = artifacts.prepare(source, uuid4(), sha, 3)
    assert [(p.first, p.last) for p in parts] == [(1, 2), (3, 3)]
    assert intake.path(source).read_bytes() == original
    assert all(p.path.is_file() for p in parts)


def test_rejects_hash_changes_and_impossible_plans_before_api(settings, tmp_path):
    settings, intake, source = prepare(settings, tmp_path)
    artifacts = ProcessingStorage(settings)
    with pytest.raises(ProcessingFault, match="changed"):
        artifacts.prepare(source, uuid4(), "0" * 64, 3)
    settings = settings.model_copy(update={"ai_max_fragments": 1})
    with pytest.raises(ProcessingFault, match="provider_input_limit"):
        ProcessingStorage(settings).prepare(source, uuid4(), intake.inspect(source)[1], 3)


def test_artifact_tampering_paths_and_process_lock(settings, tmp_path):
    settings, intake, source = prepare(settings, tmp_path, 1)
    artifacts = ProcessingStorage(settings)
    job, call = uuid4(), uuid4()
    value = {"fields": {}, "warnings": []}
    relative, sha = artifacts.save_artifact(job, call, value)
    assert artifacts.load_artifact(relative, sha) == value
    with pytest.raises(ProcessingFault, match="unsafe_path"):
        artifacts.load_artifact("../../outside.json", sha)
    (artifacts.root / relative).write_text('{"tampered":true}', encoding="utf-8")
    with pytest.raises(ProcessingFault, match="changed"):
        artifacts.load_artifact(relative, sha)
    with artifacts.worker_lock() as first:
        assert first
        with artifacts.worker_lock() as second:
            assert not second
    with artifacts.worker_lock() as recovered:
        assert recovered
