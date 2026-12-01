"""F010B synthetic metadata access; no database, PDF parser, providers or live sources."""

import builtins
import json
import os
import subprocess
from pathlib import Path

import pytest

from document_platform.domain.sources.models import Binding, SourceFault, validate_components
from document_platform.infrastructure.storage.sources import SourceStorage


def configuration(settings, tmp_path, *, root=None):
    source = root or tmp_path / "source"
    source.mkdir(exist_ok=True)
    config = tmp_path / "config"
    config.mkdir(exist_ok=True)
    path = config / "bindings.json"
    info = source.stat()
    data = {
        "version": 1,
        "bindings": [
            {
                "ref": "fixture",
                "root": str(source),
                "revision": 1,
                "dev": info.st_dev,
                "ino": info.st_ino,
            }
        ],
    }
    path.write_text(json.dumps(data), encoding="utf-8")
    value = settings.model_copy(
        update={
            "source_bindings_file": path,
            "storage_root": tmp_path / "managed",
            "tls_ca_file": tmp_path / "certs" / "ca.crt",
            "api_key_file": tmp_path / "certs" / "api.key",
        }
    )
    return SourceStorage(value), source, path


@pytest.fixture
def readonly_origin(settings, tmp_path, request):
    if os.name != "nt":
        pytest.skip("Native Windows ACL fixture; Linux positive source is a read-only mount")
    storage, source, config = configuration(settings, tmp_path)
    (source / "UFM" / "Correspondencia").mkdir(parents=True)
    (source / "UFM" / "Correspondencia" / "CAB001.PDF").write_bytes(b"synthetic-not-a-valid-pdf")
    (source / "UFM" / "CAB002.pdf").write_bytes(b"synthetic")
    (source / "UFM" / "readme.txt").write_text("synthetic", encoding="utf-8")
    (source / "OTHER").mkdir()
    (source / "OTHER" / "private.pdf").write_bytes(b"must-not-be-observed")
    mode = getattr(request, "param", None)
    if mode == "adversarial":
        os.link(source / "UFM" / "CAB002.pdf", source / "UFM" / "alias.pdf")
        outside = tmp_path / "outside"
        outside.mkdir()
        (outside / "outside.pdf").write_bytes(b"synthetic-outside")
        junction = tmp_path / "junction.ps1"
        junction.write_text(
            "param([string]$Link,[string]$Target)\n"
            "$ErrorActionPreference='Stop'\n"
            "New-Item -ItemType Junction -Path $Link -Target $Target | Out-Null\n",
            encoding="utf-8",
        )
        subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-File",
                str(junction),
                str(source / "UFM" / "escape"),
                str(outside),
            ],
            check=True,
            capture_output=True,
            text=True,
            env={
                key: value for key, value in os.environ.items() if key.casefold() != "psmodulepath"
            },
        )
    if mode == "writable_child":
        (source / "UFM" / "unsafe.pdf").write_bytes(b"synthetic-writable-child")
    script = tmp_path / "readonly-fixture.ps1"
    script.write_text(
        """param([string]$Target,[string]$Restore,[string]$Child)
$ErrorActionPreference='Stop'
$acl=Get-Acl -LiteralPath $Target
if ($Restore) {
  $acl.SetSecurityDescriptorSddlForm($Restore)
} else {
  $acl.Sddl
  $sid=[Security.Principal.WindowsIdentity]::GetCurrent().User
  $rights=[Security.AccessControl.FileSystemRights]::Write
  $rights=$rights -bor [Security.AccessControl.FileSystemRights]::Delete
  $rights=$rights -bor [Security.AccessControl.FileSystemRights]::DeleteSubdirectoriesAndFiles
  $inherit=[Security.AccessControl.InheritanceFlags]::ContainerInherit
  $inherit=$inherit -bor [Security.AccessControl.InheritanceFlags]::ObjectInherit
  $rule=[Security.AccessControl.FileSystemAccessRule]::new($sid,$rights,$inherit,[Security.AccessControl.PropagationFlags]::None,[Security.AccessControl.AccessControlType]::Deny)
  $acl.AddAccessRule($rule)
}
Set-Acl -LiteralPath $Target -AclObject $acl
if ($Child) {
  $childAcl=Get-Acl -LiteralPath $Child
  $sid=[Security.Principal.WindowsIdentity]::GetCurrent().User
  $allow=[Security.AccessControl.AccessControlType]::Allow
  $rights=[Security.AccessControl.FileSystemRights]::Write
  $rule=[Security.AccessControl.FileSystemAccessRule]::new($sid,$rights,$allow)
  $childAcl.AddAccessRule($rule)
  Set-Acl -LiteralPath $Child -AclObject $childAcl
}
""",
        encoding="utf-8",
    )
    assert source.resolve().is_relative_to(tmp_path.resolve())
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-File", str(script), str(source)],
        capture_output=True,
        text=True,
        check=True,
        env={key: value for key, value in os.environ.items() if key.casefold() != "psmodulepath"},
    )
    original = result.stdout.strip()
    if mode == "writable_child":
        subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-File",
                str(script),
                str(source),
                "",
                str(source / "UFM" / "unsafe.pdf"),
            ],
            check=True,
            capture_output=True,
            text=True,
            env={
                key: value for key, value in os.environ.items() if key.casefold() != "psmodulepath"
            },
        )
    try:
        yield storage, source, config
    finally:
        subprocess.run(
            ["powershell.exe", "-NoProfile", "-File", str(script), str(source), original],
            capture_output=True,
            text=True,
            check=True,
            env={
                key: value for key, value in os.environ.items() if key.casefold() != "psmodulepath"
            },
        )


@pytest.mark.parametrize(
    "parts",
    [
        [".."],
        ["."],
        [""],
        ["/etc"],
        ["a/b"],
        ["a\\b"],
        ["C:"],
        ["x:stream"],
        ["CON"],
        ["nul.pdf"],
        ["COM¹.pdf"],
        ["dir."],
        ["dir "],
        ["line\nbreak"],
        ["bad\x00name"],
        ["\udcff"],
        "folder",
        [3],
    ],
)
def test_reject_unsafe_or_ambiguous_components(parts):
    with pytest.raises(SourceFault):
        validate_components(parts)


def test_components_preserve_observed_case_unicode_and_zeroes():
    assert validate_components(["Correspondencia", "Carpeta_001", "Carta_Á.PDF"]) == [
        "Correspondencia",
        "Carpeta_001",
        "Carta_Á.PDF",
    ]


def test_configured_binding_does_not_probe_source(settings, tmp_path, monkeypatch):
    storage, source, config = configuration(settings, tmp_path)
    binding = storage.configured("fixture")
    assert isinstance(binding, Binding)
    assert str(source) not in repr(binding)

    def forbidden(*args, **kwargs):
        raise AssertionError("source probe is forbidden in configured()")

    monkeypatch.setattr(storage, "validate", forbidden)
    assert storage.configured("fixture") == binding
    assert storage.bindings() == [{"binding_ref": "fixture", "revision": 1}]


def test_configuration_rejects_duplicate_keys_and_forged_flags(settings, tmp_path):
    storage, source, config = configuration(settings, tmp_path)
    config.write_text('{"version":1,"version":1,"bindings":[]}', encoding="utf-8")
    with pytest.raises(SourceFault, match="invalid_binding"):
        storage.bindings()
    data = {
        "version": 1,
        "bindings": [
            {
                "ref": "fixture",
                "root": str(source),
                "revision": 1,
                "dev": source.stat().st_dev,
                "ino": source.stat().st_ino,
                "read_only": True,
            }
        ],
    }
    config.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(SourceFault, match="invalid_binding"):
        storage.binding("fixture")


def test_writable_origin_fails_closed(settings, tmp_path):
    storage, _, _ = configuration(settings, tmp_path)
    with pytest.raises(SourceFault, match="source_not_read_only"):
        storage.binding("fixture")


def test_real_readonly_metadata_walk_scope_and_no_pdf_reads(readonly_origin, monkeypatch):
    storage, source, _ = readonly_origin
    original = builtins.open

    def guarded(file, *args, **kwargs):
        path = Path(file) if isinstance(file, (str, os.PathLike)) else None
        if path and path.suffix.lower() == ".pdf" and path.is_relative_to(source):
            raise AssertionError("PDF contents must never be opened")
        return original(file, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", guarded)
    binding = storage.binding("fixture")
    rows = list(storage.walk(binding, ["UFM"], [], True))
    assert not any("OTHER" in row["path_components"] for row in rows)
    assert not any(row["kind"] == "error" for row in rows), rows
    assert {tuple(row["path_components"]) for row in rows if row["kind"] == "pdf"} == {
        ("CAB002.pdf",),
        ("Correspondencia", "CAB001.PDF"),
    }
    assert all(row["size_bytes"] > 0 for row in rows if row["kind"] == "pdf")
    assert [row["name"] for row in storage.walk(binding, ["UFM"], [], False)].count(
        "Correspondencia"
    ) == 1


def test_binding_revision_change_invalidates_without_source_probe(readonly_origin):
    storage, source, config = readonly_origin
    binding = storage.binding("fixture")
    data = json.loads(config.read_text(encoding="utf-8"))
    data["bindings"][0]["revision"] = 2
    config.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(SourceFault, match="source_changed"):
        storage.validate(binding)
    assert storage.configured("fixture").revision == 2


def test_managed_or_private_overlap_is_rejected_before_source_access(settings, tmp_path):
    storage, source, _ = configuration(settings, tmp_path)
    storage.settings = storage.settings.model_copy(update={"storage_root": source / "managed"})
    with pytest.raises(SourceFault, match="unsafe_path"):
        storage.binding("fixture")


def test_directory_handles_are_closed_on_early_stop(readonly_origin):
    storage, _, _ = readonly_origin
    binding = storage.binding("fixture")
    iterator = storage.walk(binding, ["UFM"], [], True)
    next(iterator)
    iterator.close()
    assert storage.binding("fixture") == binding


@pytest.mark.parametrize("readonly_origin", ["adversarial"], indirect=True)
def test_hardlinks_and_junction_escape_are_excluded(readonly_origin):
    storage, _, _ = readonly_origin
    rows = list(storage.walk(storage.binding("fixture"), ["UFM"], [], True))
    indexed = {row["name"]: row for row in rows}
    assert indexed["escape"]["reason"] == "unsafe_entry"
    assert indexed["alias.pdf"]["reason"] == "hardlink"
    assert indexed["CAB002.pdf"]["reason"] == "hardlink"
    assert not any(row["name"] == "outside.pdf" for row in rows)
    assert all(
        indexed[name]["kind"] == "excluded" for name in ("escape", "alias.pdf", "CAB002.pdf")
    )


@pytest.mark.parametrize("readonly_origin", ["writable_child"], indirect=True)
def test_explicit_writable_child_acl_is_excluded(readonly_origin):
    storage, _, _ = readonly_origin
    rows = list(storage.walk(storage.binding("fixture"), ["UFM"], [], True))
    child = next(row for row in rows if row["name"] == "unsafe.pdf")
    assert child["kind"] == "excluded"
    assert child["reason"] == "source_not_read_only"


def test_root_replacement_cannot_reuse_configured_identity(settings, tmp_path):
    storage, source, _ = configuration(settings, tmp_path)
    binding = storage.configured("fixture")
    source.rename(tmp_path / "former-source")
    source.mkdir()
    with pytest.raises(SourceFault, match="source_changed"):
        storage.validate(binding)


def test_disconnected_configured_binding_remains_readable(settings, tmp_path):
    storage, source, _ = configuration(settings, tmp_path)
    binding = storage.configured("fixture")
    source.rmdir()
    assert storage.configured("fixture") == binding
    assert storage.bindings() == [{"binding_ref": "fixture", "revision": 1}]
    with pytest.raises(SourceFault, match="source_unavailable"):
        storage.validate(binding)


def test_depth_budget_reports_partial_without_descending(readonly_origin):
    storage, _, _ = readonly_origin
    storage.settings = storage.settings.model_copy(update={"source_max_depth": 1})
    rows = list(storage.walk(storage.binding("fixture"), ["UFM"], [], True))
    assert any(row["kind"] == "error" and row["reason"] == "resource_limit" for row in rows)
    assert not any(row["name"] == "CAB001.PDF" for row in rows)
    assert any(row["name"] == "CAB002.pdf" for row in rows)
