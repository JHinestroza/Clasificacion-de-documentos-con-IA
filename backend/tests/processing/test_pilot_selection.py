"""Bounded selection of the second synthetic pilot without a live provider."""

import hashlib
import json
from unittest.mock import Mock
from uuid import uuid4

import pytest

from document_platform.infrastructure.ai.pilot import PILOT_MODEL
from document_platform.pilot_cli import describe
from scripts import pilot


def test_unknown_selection_never_reaches_docker_or_database(monkeypatch):
    docker = Mock()
    database = Mock()
    monkeypatch.setattr(pilot, "compose", docker)
    monkeypatch.setattr("document_platform.pilot_cli.connect_database", database)
    with pytest.raises(ValueError, match="Unsupported synthetic"):
        pilot.job_description({}, "CAB99")
    with pytest.raises(ValueError, match="Unsupported synthetic"):
        describe(None, "CAB99")
    docker.assert_not_called()
    database.assert_not_called()


def test_comparison_allowance_is_bound_to_its_job_and_original_fixture(tmp_path, monkeypatch):
    data = b"one synthetic comparison fixture"
    source = tmp_path / ".local/pilot/fixtures/PILOT001.pdf"
    source.parent.mkdir(parents=True)
    source.write_bytes(data)
    row = {
        "code": "PILOT002",
        "pages": 1,
        "state": "queued",
        "calls": 0,
        "sha256": hashlib.sha256(data).hexdigest(),
        "job_id": str(uuid4()),
        "profile_id": str(uuid4()),
        "model": PILOT_MODEL,
    }
    monkeypatch.setattr(pilot, "ROOT", tmp_path)
    selection = Mock(return_value=row)
    monkeypatch.setattr(pilot, "job_description", selection)
    pilot.approve({}, "2", "Synthetic comparison; no paid call", True, "PILOT002")
    selection.assert_called_once_with({}, "PILOT002")
    approval = json.loads((tmp_path / ".local/pilot/approval.json").read_bytes())
    assert approval["job_id"] == row["job_id"] and approval["profile_id"] == row["profile_id"]
    assert approval["document_sha256"] == row["sha256"] and approval["budget_usd"] == "2"


@pytest.mark.parametrize("change", [{"calls": 1}, {"state": "succeeded"}, {"sha256": "b" * 64}])
def test_completed_or_changed_comparison_never_creates_an_allowance(tmp_path, monkeypatch, change):
    source = tmp_path / ".local/pilot/fixtures/PILOT001.pdf"
    source.parent.mkdir(parents=True)
    source.write_bytes(b"synthetic")
    row = {
        "code": "PILOT002",
        "pages": 1,
        "state": "queued",
        "calls": 0,
        "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
    } | change
    monkeypatch.setattr(pilot, "ROOT", tmp_path)
    monkeypatch.setattr(pilot, "job_description", lambda *_: row)
    with pytest.raises(ValueError, match="Only the queued"):
        pilot.approve({}, "2", "Synthetic comparison", True, "PILOT002")
    assert not (tmp_path / ".local/pilot/approval.json").exists()
