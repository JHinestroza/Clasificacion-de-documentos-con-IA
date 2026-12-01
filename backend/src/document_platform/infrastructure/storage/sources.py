"""Metadata-only source access anchored to verified, read-only directory handles.

Windows uses native relative opens/enumeration and effective-token AccessCheck. Linux
uses directory descriptors, O_PATH metadata handles and kernel mount IDs. Neither
adapter reads PDF content or changes filesystem permissions. Budgets are cooperative:
a blocked filesystem call is not advertised as a hard deadline.
"""

import ctypes
import hashlib
import json
import os
import re
import stat
import struct
from collections.abc import Iterator
from contextlib import contextmanager
from ctypes import wintypes
from pathlib import Path
from typing import Any

from document_platform.config import Settings
from document_platform.domain.sources.models import (
    REFERENCE,
    Binding,
    Record,
    SourceFault,
    validate_components,
)

_REPARSE = 0x400
_INVALID_HANDLE = ctypes.c_void_p(-1).value


def _pairs(items: list[tuple[str, Any]]) -> Record:
    result: Record = {}
    for key, value in items:
        if key in result:
            raise SourceFault("invalid_binding")
        result[key] = value
    return result


def _integer(value: object, *, positive: bool = False) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < int(positive):
        raise SourceFault("invalid_binding")
    return value


def _parents(path: Path) -> None:
    for part in (path, *path.parents):
        info = part.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & _REPARSE:
            raise SourceFault("unsafe_path")


def _contained(first: Path, second: Path) -> bool:
    return first == second or first in second.parents or second in first.parents


def _win_apis() -> tuple[Any, Any, Any]:
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    security = ctypes.WinDLL("advapi32", use_last_error=True)
    native = ctypes.WinDLL("ntdll", use_last_error=True)
    kernel.CreateFileW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HANDLE,
    ]
    kernel.CreateFileW.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.GetFileInformationByHandle.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
    kernel.GetFileInformationByHandleEx.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.DWORD,
    ]
    kernel.GetFileType.argtypes = [wintypes.HANDLE]
    kernel.GetFinalPathNameByHandleW.argtypes = [
        wintypes.HANDLE,
        wintypes.LPWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
    ]
    kernel.GetDriveTypeW.argtypes = [wintypes.LPCWSTR]
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    security.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p]
    security.DuplicateToken.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p]
    security.GetSecurityInfo.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        wintypes.DWORD,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
    ]
    security.AccessCheck.argtypes = [
        ctypes.c_void_p,
        wintypes.HANDLE,
        wintypes.DWORD,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
    ]
    native.NtCreateFile.argtypes = [
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.ULONG,
        wintypes.ULONG,
        wintypes.ULONG,
        wintypes.ULONG,
        ctypes.c_void_p,
        wintypes.ULONG,
    ]
    native.NtCreateFile.restype = ctypes.c_long
    native.NtQueryDirectoryFile.argtypes = [
        wintypes.HANDLE,
        wintypes.HANDLE,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.ULONG,
        ctypes.c_int,
        ctypes.c_ubyte,
        ctypes.c_void_p,
        ctypes.c_ubyte,
    ]
    native.NtQueryDirectoryFile.restype = ctypes.c_long
    return kernel, security, native


class _FileInformation(ctypes.Structure):
    _fields_ = [
        ("attributes", wintypes.DWORD),
        ("creation", wintypes.FILETIME),
        ("access", wintypes.FILETIME),
        ("write", wintypes.FILETIME),
        ("volume", wintypes.DWORD),
        ("size_high", wintypes.DWORD),
        ("size_low", wintypes.DWORD),
        ("links", wintypes.DWORD),
        ("index_high", wintypes.DWORD),
        ("index_low", wintypes.DWORD),
    ]


class _FileIdInformation(ctypes.Structure):
    _fields_ = [("volume", ctypes.c_uint64), ("identifier", ctypes.c_ubyte * 16)]


class _UnicodeString(ctypes.Structure):
    _fields_ = [
        ("Length", wintypes.USHORT),
        ("MaximumLength", wintypes.USHORT),
        ("Buffer", ctypes.c_void_p),
    ]


class _ObjectAttributes(ctypes.Structure):
    _fields_ = [
        ("Length", wintypes.ULONG),
        ("RootDirectory", wintypes.HANDLE),
        ("ObjectName", ctypes.POINTER(_UnicodeString)),
        ("Attributes", wintypes.ULONG),
        ("SecurityDescriptor", ctypes.c_void_p),
        ("SecurityQualityOfService", ctypes.c_void_p),
    ]


class _IoStatus(ctypes.Structure):
    _fields_ = [("Status", ctypes.c_void_p), ("Information", ctypes.c_size_t)]


class _GenericMapping(ctypes.Structure):
    _fields_ = [
        (name, wintypes.DWORD)
        for name in ("GenericRead", "GenericWrite", "GenericExecute", "GenericAll")
    ]


def _win_info(handle: int) -> _FileInformation:
    kernel, _, _ = _win_apis()
    information = _FileInformation()
    if kernel.GetFileType(handle) != 1:
        raise SourceFault("unsafe_entry")
    if not kernel.GetFileInformationByHandle(handle, ctypes.byref(information)):
        raise SourceFault("source_unavailable")
    if information.attributes & _REPARSE:
        raise SourceFault("unsafe_entry")
    return information


def _win_final_path(handle: int) -> Path:
    kernel, _, _ = _win_apis()
    size = kernel.GetFinalPathNameByHandleW(handle, None, 0, 0)
    if not size or size > 32768:
        raise SourceFault("unsupported_origin")
    buffer = ctypes.create_unicode_buffer(size + 1)
    actual = kernel.GetFinalPathNameByHandleW(handle, buffer, len(buffer), 0)
    if not actual or actual >= len(buffer):
        raise SourceFault("source_changed")
    value = buffer.value
    if value.startswith("\\\\?\\UNC\\"):
        raise SourceFault("unsupported_origin")
    if value.startswith("\\\\?\\"):
        value = value[4:]
    return Path(value)


def _win_identity(handle: int) -> tuple[int, int]:
    """FILE_ID_INFO matches Python 3.14 Windows stat volume/file identifiers."""
    kernel, _, _ = _win_apis()
    information = _FileIdInformation()
    if not kernel.GetFileInformationByHandleEx(
        handle, 18, ctypes.byref(information), ctypes.sizeof(information)
    ):
        raise SourceFault("unsupported_origin")
    return int(information.volume), int.from_bytes(information.identifier, "little")


def _win_readonly(handle: int) -> None:
    """Check effective process-token rights on the opened object, not a write probe."""
    kernel, security, _ = _win_apis()
    descriptor = ctypes.c_void_p()
    token, duplicate = wintypes.HANDLE(), wintypes.HANDLE()
    if (
        security.GetSecurityInfo(handle, 1, 7, None, None, None, None, ctypes.byref(descriptor))
        != 0
    ):
        raise SourceFault("unsupported_origin")
    try:
        if not security.OpenProcessToken(kernel.GetCurrentProcess(), 0xA, ctypes.byref(token)):
            raise SourceFault("unsupported_origin")
        if not security.DuplicateToken(token, 2, ctypes.byref(duplicate)):
            raise SourceFault("unsupported_origin")
        mapping = _GenericMapping(0x120089, 0x120116, 0x1200A0, 0x1F01FF)
        size = wintypes.DWORD(4096)
        privilege = ctypes.create_string_buffer(size.value)
        granted, allowed = wintypes.DWORD(), wintypes.BOOL()
        if not security.AccessCheck(
            descriptor,
            duplicate,
            0x02000000,
            ctypes.byref(mapping),
            privilege,
            ctypes.byref(size),
            ctypes.byref(granted),
            ctypes.byref(allowed),
        ):
            raise SourceFault("unsupported_origin")
        # Create/write/append/EA/attributes/delete, including DELETE_CHILD for directories.
        if not allowed.value or granted.value & 0x10156:
            raise SourceFault("source_not_read_only")
    finally:
        if duplicate.value:
            kernel.CloseHandle(duplicate)
        if token.value:
            kernel.CloseHandle(token)
        kernel.LocalFree(descriptor)


@contextmanager
def _win_root(path: Path) -> Iterator[int]:
    kernel, _, _ = _win_apis()
    if kernel.GetDriveTypeW(path.anchor) not in {2, 3, 5, 6}:
        raise SourceFault("unsupported_origin")
    handle = kernel.CreateFileW(str(path), 0x120081, 1, None, 3, 0x02200000, None)
    if handle in (None, _INVALID_HANDLE):
        raise SourceFault("source_unavailable")
    try:
        _win_info(int(handle))
        if _win_final_path(int(handle)) != path.resolve():
            raise SourceFault("source_changed")
        yield int(handle)
    finally:
        kernel.CloseHandle(handle)


@contextmanager
def _win_child(parent: int, name: str, *, directory: bool) -> Iterator[int]:
    kernel, _, native = _win_apis()
    buffer = ctypes.create_unicode_buffer(name)
    encoded_length = len(name.encode("utf-16-le"))
    string = _UnicodeString(
        encoded_length, encoded_length + 2, ctypes.cast(buffer, ctypes.c_void_p)
    )
    attributes = _ObjectAttributes(
        ctypes.sizeof(_ObjectAttributes), parent, ctypes.pointer(string), 0, None, None
    )
    result = wintypes.HANDLE()
    status = _IoStatus()
    options = 0x00200020 | (1 if directory else 0x40)
    access = 0x120080 | (1 if directory else 0)
    returned = native.NtCreateFile(
        ctypes.byref(result),
        access,
        ctypes.byref(attributes),
        ctypes.byref(status),
        None,
        0,
        1,
        1,
        options,
        None,
        0,
    )
    if returned < 0 or not result.value:
        raise SourceFault("source_unavailable")
    try:
        _win_info(int(result.value))
        yield int(result.value)
    finally:
        kernel.CloseHandle(result)


def _win_names(handle: int) -> Iterator[tuple[str, int]]:
    _, _, native = _win_apis()
    buffer = ctypes.create_string_buffer(65536)
    first = True
    while True:
        status = _IoStatus()
        returned = native.NtQueryDirectoryFile(
            handle,
            None,
            None,
            None,
            ctypes.byref(status),
            buffer,
            len(buffer),
            37,
            0,
            None,
            int(first),
        )
        first = False
        code = returned & 0xFFFFFFFF
        if code == 0x80000006:
            return
        if code not in {0, 0x80000005}:
            raise SourceFault("source_unavailable")
        raw = buffer.raw[: status.Information]
        position = 0
        while position + 104 <= len(raw):
            (next_offset,) = struct.unpack_from("<I", raw, position)
            (name_length,) = struct.unpack_from("<I", raw, position + 60)
            if name_length > len(raw) - position - 104:
                raise SourceFault("source_changed")
            try:
                name = raw[position + 104 : position + 104 + name_length].decode("utf-16-le")
            except UnicodeError:
                name = ""
            if name not in {".", ".."}:
                (attributes,) = struct.unpack_from("<I", raw, position + 56)
                yield name, attributes
            if next_offset == 0:
                break
            position += next_offset


def _posix_flag(name: str) -> int:
    value = getattr(os, name, None)
    if not isinstance(value, int):
        raise SourceFault("unsupported_origin")
    return value


def _directory_flags() -> int:
    return (
        os.O_RDONLY
        | _posix_flag("O_DIRECTORY")
        | _posix_flag("O_NOFOLLOW")
        | _posix_flag("O_CLOEXEC")
    )


def _metadata_flags() -> int:
    return _posix_flag("O_PATH") | _posix_flag("O_NOFOLLOW") | _posix_flag("O_CLOEXEC")


def _posix_readonly(fd: int) -> None:
    statvfs = getattr(os, "fstatvfs", None)
    if statvfs is None:
        raise SourceFault("unsupported_origin")
    if not int(statvfs(fd).f_flag) & _posix_flag("ST_RDONLY"):
        raise SourceFault("source_not_read_only")


def _mounts() -> list[tuple[int, str, str, Path, str]]:
    """Kernel mount IDs identify bind mounts even when st_dev stays the same."""
    result = []
    for line in Path("/proc/self/mountinfo").read_text(encoding="utf-8").splitlines():
        head, tail = line.split(" - ", 1)
        fields = head.split()
        filesystem = tail.split()[0]

        def unescape(value: str) -> str:
            return re.sub(r"\\([0-7]{3})", lambda match: chr(int(match[1], 8)), value)

        result.append(
            (int(fields[0]), fields[2], unescape(fields[3]), Path(unescape(fields[4])), filesystem)
        )
    return result


def _mount_id(fd: int) -> int:
    value = Path(f"/proc/self/fdinfo/{fd}").read_text(encoding="ascii")
    match = re.search(r"^mnt_id:\s*(\d+)$", value, re.M)
    if match is None:
        raise SourceFault("unsupported_origin")
    return int(match[1])


def _physical(path: Path, mounts: list[tuple[int, str, str, Path, str]]) -> tuple[str, Path]:
    choices = [row for row in mounts if path == row[3] or row[3] in path.parents]
    if not choices:
        raise SourceFault("unsupported_origin")
    row = max(choices, key=lambda item: len(item[3].parts))
    return row[1], Path(row[2]) / path.relative_to(row[3])


def _row(
    parts: list[str],
    name: str,
    kind: str,
    *,
    size: int | None = None,
    mtime: int | None = None,
    reason: str | None = None,
) -> Record:
    return {
        "path_components": parts,
        "name": name,
        "kind": kind,
        "size_bytes": size,
        "mtime_ns": mtime,
        "reason": reason,
    }


class SourceStorage:
    """Read allowlisted source metadata; constructing this adapter performs no I/O."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def _configuration(self) -> list[Record]:
        file = self.settings.source_bindings_file
        if file is None:
            return []
        try:
            path = Path(file).absolute()
            _parents(path)
            if not path.is_file():
                raise SourceFault("invalid_binding")
            with path.open("rb") as stream:
                encoded = stream.read(65537)
            if len(encoded) > 65536:
                raise SourceFault("invalid_binding")
            data = json.loads(encoded.decode("utf-8"), object_pairs_hook=_pairs)
            if not isinstance(data, dict) or set(data) != {"version", "bindings"}:
                raise SourceFault("invalid_binding")
            if type(data["version"]) is not int or data["version"] != 1:
                raise SourceFault("invalid_binding")
            rows = data["bindings"]
            if not isinstance(rows, list) or len(rows) > 100:
                raise SourceFault("invalid_binding")
            seen = set()
            for row in rows:
                if not isinstance(row, dict) or set(row) != {
                    "ref",
                    "root",
                    "revision",
                    "dev",
                    "ino",
                }:
                    raise SourceFault("invalid_binding")
                if not isinstance(row["ref"], str) or REFERENCE.fullmatch(row["ref"]) is None:
                    raise SourceFault("invalid_binding")
                if row["ref"] in seen or not isinstance(row["root"], str):
                    raise SourceFault("invalid_binding")
                seen.add(row["ref"])
                _integer(row["revision"], positive=True)
                _integer(row["dev"])
                _integer(row["ino"], positive=True)
                root = Path(row["root"])
                if not root.is_absolute() or row["root"].startswith(("\\\\", "//")):
                    raise SourceFault("invalid_binding")
                if not row["root"].isprintable():
                    raise SourceFault("invalid_binding")
            return rows
        except SourceFault:
            raise
        except (OSError, ValueError, TypeError):
            raise SourceFault("invalid_binding") from None

    def bindings(self) -> list[Record]:
        return [
            {"binding_ref": row["ref"], "revision": row["revision"]}
            for row in self._configuration()
        ]

    def configured(self, ref: str) -> Binding:
        """Read only trusted configuration; no access/probe of the source itself."""
        for row in self._configuration():
            if row["ref"] == ref:
                fingerprint = hashlib.sha256(
                    json.dumps(
                        row, ensure_ascii=True, sort_keys=True, separators=(",", ":")
                    ).encode()
                ).hexdigest()
                return Binding(
                    ref, row["revision"], fingerprint, Path(row["root"]), row["dev"], row["ino"]
                )
        raise SourceFault("invalid_binding")

    def binding(self, ref: str) -> Binding:
        binding = self.configured(ref)
        self.validate(binding)
        return binding

    def _protected(self) -> list[Path]:
        settings = self.settings
        values = [settings.storage_root, settings.tls_ca_file.parent]
        if settings.api_key_file is not None:
            values.append(settings.api_key_file.parent)
        if settings.source_bindings_file is not None:
            values.append(settings.source_bindings_file)
        return [Path(value).absolute().resolve() for value in values]

    def validate(self, binding: Binding) -> None:
        try:
            if self.configured(binding.ref) != binding:
                raise SourceFault("source_changed")
            _parents(binding.root)
            resolved = binding.root.resolve()
            protected = self._protected()
            if any(_contained(resolved, target) for target in protected):
                raise SourceFault("unsafe_path")
            if os.name == "nt":
                with _win_root(binding.root) as handle:
                    info = _win_info(handle)
                    if _win_identity(handle) != (binding.dev, binding.ino):
                        raise SourceFault("source_changed")
                    if not info.attributes & 0x10:
                        raise SourceFault("unsafe_path")
                    _win_readonly(handle)
            elif os.name == "posix" and hasattr(os, "O_PATH"):
                flags = _directory_flags()
                fd = os.open(binding.root, flags)
                try:
                    posix_info = os.fstat(fd)
                    if (posix_info.st_dev, posix_info.st_ino) != (binding.dev, binding.ino):
                        raise SourceFault("source_changed")
                    _posix_readonly(fd)
                    mounts = _mounts()
                    mount_id = _mount_id(fd)
                    row = next((m for m in mounts if m[0] == mount_id), None)
                    if row is None or row[4] not in {
                        "ext2",
                        "ext3",
                        "ext4",
                        "xfs",
                        "btrfs",
                        "tmpfs",
                        "overlay",
                        "vfat",
                        "exfat",
                        "ntfs",
                        "ntfs3",
                        "virtiofs",
                    }:
                        raise SourceFault("unsupported_origin")
                    source_device, source_path = _physical(resolved, mounts)
                    for target in protected:
                        device, path = _physical(target, mounts)
                        if source_device == device and _contained(source_path, path):
                            raise SourceFault("unsafe_path")
                finally:
                    os.close(fd)
            else:
                raise SourceFault("unsupported_origin")
        except SourceFault:
            raise
        except (OSError, ValueError):
            raise SourceFault("source_unavailable") from None

    def walk(
        self,
        binding: Binding,
        scope_components: list[str],
        selected_components: list[str],
        recursive: bool,
    ) -> Iterator[Record]:
        """Yield bounded individual metadata observations, with live handles closed on close()."""
        scope = validate_components(scope_components)
        selection = validate_components(selected_components)
        self.validate(binding)
        try:
            if os.name == "nt":
                with _win_root(binding.root) as handle:
                    if _win_identity(handle) != (binding.dev, binding.ino):
                        raise SourceFault("source_changed")
                    _win_readonly(handle)
                    yield from self._win_descend(handle, scope + selection, selection, recursive)
            else:
                fd = os.open(binding.root, _directory_flags())
                try:
                    info = os.fstat(fd)
                    if (info.st_dev, info.st_ino) != (binding.dev, binding.ino):
                        raise SourceFault("source_changed")
                    _posix_readonly(fd)
                    yield from self._posix_descend(
                        fd, scope + selection, selection, recursive, _mount_id(fd)
                    )
                finally:
                    os.close(fd)
            self.validate(binding)
        except SourceFault:
            raise
        except (OSError, ValueError):
            raise SourceFault("source_unavailable") from None

    def _win_descend(
        self, handle: int, remaining: list[str], parts: list[str], recursive: bool
    ) -> Iterator[Record]:
        if remaining:
            with _win_child(handle, remaining[0], directory=True) as child:
                _win_readonly(child)
                yield from self._win_descend(child, remaining[1:], parts, recursive)
            return
        yield from self._win_walk(handle, parts, recursive)

    def _win_walk(self, handle: int, parts: list[str], recursive: bool) -> Iterator[Record]:
        before = _win_info(handle)
        _win_readonly(handle)
        for name, attributes in _win_names(handle):
            try:
                validate_components([name])
            except SourceFault:
                yield _row(parts, "", "excluded", reason="unsupported_name")
                continue
            full = parts + [name]
            if attributes & _REPARSE:
                yield _row(full, name, "excluded", reason="unsafe_entry")
                continue
            directory = bool(attributes & 0x10)
            try:
                with _win_child(handle, name, directory=directory) as child:
                    info = _win_info(child)
                    _win_readonly(child)
                    if directory:
                        yield _row(full, name, "directory")
                        if recursive:
                            if len(full) >= self.settings.source_max_depth:
                                yield _row(full, name, "error", reason="resource_limit")
                            else:
                                yield from self._win_walk(child, full, recursive)
                    elif info.links > 1:
                        yield _row(full, name, "excluded", reason="hardlink")
                    else:
                        mtime = (
                            ((info.write.dwHighDateTime << 32) | info.write.dwLowDateTime)
                            - 116444736000000000
                        ) * 100
                        yield _row(
                            full,
                            name,
                            "pdf" if name.lower().endswith(".pdf") else "file",
                            size=(info.size_high << 32) | info.size_low,
                            mtime=mtime,
                        )
            except SourceFault as exc:
                yield _row(full, name, "error" if directory else "excluded", reason=exc.reason)
        after = _win_info(handle)
        if (before.write.dwHighDateTime, before.write.dwLowDateTime) != (
            after.write.dwHighDateTime,
            after.write.dwLowDateTime,
        ):
            raise SourceFault("source_changed")

    def _posix_descend(
        self, fd: int, remaining: list[str], parts: list[str], recursive: bool, mount_id: int
    ) -> Iterator[Record]:
        if remaining:
            child = os.open(remaining[0], _directory_flags(), dir_fd=fd)
            try:
                if _mount_id(child) != mount_id:
                    raise SourceFault("submount")
                yield from self._posix_descend(child, remaining[1:], parts, recursive, mount_id)
            finally:
                os.close(child)
            return
        yield from self._posix_walk(fd, parts, recursive, mount_id)

    def _posix_walk(
        self, fd: int, parts: list[str], recursive: bool, mount_id: int
    ) -> Iterator[Record]:
        before = os.fstat(fd)
        _posix_readonly(fd)
        with os.scandir(fd) as entries:
            for entry in entries:
                _posix_readonly(fd)
                try:
                    validate_components([entry.name])
                except SourceFault:
                    yield _row(parts, "", "excluded", reason="unsupported_name")
                    continue
                full = parts + [entry.name]
                child = -1
                try:
                    # O_PATH grants metadata only; there is no descriptor with PDF read access.
                    child = os.open(entry.name, _metadata_flags(), dir_fd=fd)
                    info = os.fstat(child)
                    if _mount_id(child) != mount_id:
                        yield _row(full, entry.name, "excluded", reason="submount")
                    elif stat.S_ISDIR(info.st_mode):
                        yield _row(full, entry.name, "directory")
                        if recursive:
                            if len(full) >= self.settings.source_max_depth:
                                yield _row(full, entry.name, "error", reason="resource_limit")
                            else:
                                directory = os.open(
                                    entry.name,
                                    _directory_flags(),
                                    dir_fd=fd,
                                )
                                try:
                                    if _mount_id(directory) != mount_id:
                                        raise SourceFault("submount")
                                    if os.fstat(directory).st_ino != info.st_ino:
                                        raise SourceFault("source_changed")
                                    yield from self._posix_walk(
                                        directory, full, recursive, mount_id
                                    )
                                finally:
                                    os.close(directory)
                    elif stat.S_ISREG(info.st_mode):
                        if info.st_nlink > 1:
                            yield _row(full, entry.name, "excluded", reason="hardlink")
                        else:
                            yield _row(
                                full,
                                entry.name,
                                "pdf" if entry.name.lower().endswith(".pdf") else "file",
                                size=info.st_size,
                                mtime=info.st_mtime_ns,
                            )
                    else:
                        yield _row(full, entry.name, "excluded", reason="unsafe_entry")
                except SourceFault as exc:
                    yield _row(full, entry.name, "error", reason=exc.reason)
                except OSError:
                    yield _row(full, entry.name, "error", reason="access_denied")
                finally:
                    if child >= 0:
                        os.close(child)
        if os.fstat(fd).st_mtime_ns != before.st_mtime_ns:
            raise SourceFault("source_changed")
