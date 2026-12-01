"""Small fail-closed source policy checks without PostgreSQL or filesystem access."""

from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from document_platform.application.sources.service import SourceService
from document_platform.domain.identity.models import ConflictError
from document_platform.domain.sources.models import Binding


def test_distinct_binding_roots_on_same_device_cannot_hide_nested_mount_aliases():
    left = Binding("left", 1, "a" * 64, Path("X:/lexical-a"), 10, 20)
    right = Binding("right", 1, "b" * 64, Path("X:/different-alias"), 10, 30)
    candidate = dict(id=uuid4(), fonds_id=uuid4(), binding_ref="left", prefix_components=[])
    other = dict(id=uuid4(), fonds_id=uuid4(), binding_ref="right", prefix_components=[])
    repo = SimpleNamespace(active_scopes=lambda: [other])
    with pytest.raises(ConflictError):
        SourceService._overlap(repo, candidate, {"left": left, "right": right})


def test_shared_binding_allows_disjoint_scope_prefixes_and_blocks_parent():
    binding = Binding("shared", 1, "a" * 64, Path("X:/synthetic"), 1, 2)
    candidate = dict(id=uuid4(), fonds_id=uuid4(), binding_ref="shared", prefix_components=["A"])
    other = dict(id=uuid4(), fonds_id=uuid4(), binding_ref="shared", prefix_components=["B"])
    repo = SimpleNamespace(active_scopes=lambda: [other])
    SourceService._overlap(repo, candidate, {"shared": binding})
    candidate["prefix_components"] = []
    with pytest.raises(ConflictError):
        SourceService._overlap(repo, candidate, {"shared": binding})
