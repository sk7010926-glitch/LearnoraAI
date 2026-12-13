"""Windows private storage boundary. No fallback root or caller-supplied paths."""
import ctypes as c
import msvcrt
import os
import re
import uuid
import winreg
from contextlib import ExitStack, contextmanager
from ctypes import wintypes as w
from pathlib import Path


class StorageDenied(RuntimeError):
    """Only fixed diagnostic codes leave the guard."""


def _require(condition, code):
    if not condition:
        raise StorageDenied(code)


# Declare pointer widths explicitly for 64-bit Windows.
_kernel = c.WinDLL("kernel32", use_last_error=True)
_security = c.WinDLL("advapi32", use_last_error=True)
_ptr = c.c_void_p
_out = c.POINTER(_ptr)


def _bind(lib, name, result, *args):
    fn = getattr(lib, name)
    fn.argtypes, fn.restype = args, result
    return fn


_open = _bind(_kernel, "CreateFileW", w.HANDLE, w.LPCWSTR, w.DWORD, w.DWORD,
              _ptr, w.DWORD, w.DWORD, w.HANDLE)
_close = _bind(_kernel, "CloseHandle", w.BOOL, w.HANDLE)
_final = _bind(_kernel, "GetFinalPathNameByHandleW", w.DWORD,
               w.HANDLE, w.LPWSTR, w.DWORD, w.DWORD)
_get_info = _bind(_kernel, "GetFileInformationByHandleEx", w.BOOL,
                  w.HANDLE, c.c_int, _ptr, w.DWORD)
_free = _bind(_kernel, "LocalFree", _ptr, _ptr)
_get_sd = _bind(_security, "GetSecurityInfo", w.DWORD, w.HANDLE, w.DWORD,
                w.DWORD, _out, _out, _out, _out, _out)
_get_ace = _bind(_security, "GetAce", w.BOOL, _ptr, w.DWORD, _out)
_equal = _bind(_security, "EqualSid", w.BOOL, _ptr, _ptr)
_control = _bind(_security, "GetSecurityDescriptorControl", w.BOOL, _ptr,
                 c.POINTER(w.WORD), c.POINTER(w.DWORD))
_open_token = _bind(_security, "OpenProcessToken", w.BOOL, w.HANDLE, w.DWORD, _out)
_token_info = _bind(_security, "GetTokenInformation", w.BOOL, w.HANDLE,
                    w.DWORD, _ptr, w.DWORD, c.POINTER(w.DWORD))

_READ_CONTROL = 0x20000
_OPEN_REPARSE = 0x00200000
_DIRECTORY = 0x02000000
_DELETE_ON_CLOSE = 0x04000000
_INVALID = _ptr(-1).value
_REPOSITORY = Path(__file__).resolve().parents[3]


def _check_acl(handle, directory):
    """Require the Phase 3D owner-only DACL, including inheritance for children."""
    owner, acl, descriptor, token = (_ptr() for _ in range(4))
    with ExitStack() as stack:
        # SE_FILE_OBJECT, OWNER_SECURITY_INFORMATION | DACL_SECURITY_INFORMATION
        _require(_get_sd(handle, 1, 5, c.byref(owner), None, c.byref(acl), None,
                         c.byref(descriptor)) == 0, "acl_unknown")
        stack.callback(_free, descriptor)
        _require(owner.value and acl.value, "acl_unknown")
        _require(_open_token(_ptr(-1), 8, c.byref(token)), "identity_unknown")
        stack.callback(_close, token)
        user = c.create_string_buffer(256)
        size = w.DWORD()
        _require(_token_info(token, 1, user, len(user), c.byref(size)), "identity_unknown")
        sid = _ptr.from_buffer(user)
        _require(_equal(owner, sid), "owner_mismatch")
        flags, revision = w.WORD(), w.DWORD()
        _require(_control(descriptor, c.byref(flags), c.byref(revision)), "acl_unknown")
        if directory:
            _require(flags.value & 0x1000, "acl_inheritance")  # SE_DACL_PROTECTED
        # ACL.AceCount at byte 4. Only a single ordinary full-control allow
        # entry is accepted. Reject extra grants, null ACLs and unusual ACEs.
        _require(w.WORD.from_address(acl.value + 4).value == 1, "acl_shared")
        ace = _ptr()
        _require(_get_ace(acl, 0, c.byref(ace)), "acl_unknown")
        kind, inheritance = c.string_at(ace, 2)
        _require(kind == 0 and inheritance == (3 if directory else 16), "acl_inheritance")
        _require(w.DWORD.from_address(ace.value + 4).value == 0x1F01FF
                 and _equal(ace.value + 8, sid), "acl_shared")


def _local_app_data():
    buf = c.create_unicode_buffer(260)
    # CSIDL_LOCAL_APPDATA, without CREATE. Do not create missing locations.
    _require(c.windll.shell32.SHGetFolderPathW(None, 28, None, 0, buf) == 0,
             "location_unknown")
    base = Path(buf.value)
    _require(base.is_absolute() and base == Path(os.environ["LOCALAPPDATA"]),
             "location_mismatch")
    _require(re.fullmatch(r"[A-Za-z]:", base.drive)
             and c.windll.kernel32.GetDriveTypeW(base.anchor) == 3, "drive_unsafe")
    return base


def _sync_roots():
    """Read Windows registered providers and OneDrive environment hints afresh."""
    key = r"Software\Microsoft\Windows\CurrentVersion\Explorer\SyncRootManager"
    roots = {os.environ[k] for k in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial")
             if os.environ.get(k)}
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        with winreg.OpenKey(hive, key) as manager:
            count = winreg.QueryInfoKey(manager)[0]
            for i in range(count):
                provider = winreg.EnumKey(manager, i)
                with winreg.OpenKey(manager, provider + r"\UserSyncRoots") as users:
                    values = winreg.QueryInfoKey(users)[1]
                    _require(values > 0, "sync_unknown")
                    for j in range(values):
                        _, path, kind = winreg.EnumValue(users, j)
                        _require(kind in (winreg.REG_SZ, winreg.REG_EXPAND_SZ)
                                 and path, "sync_unknown")
                        roots.add(os.path.expandvars(path))
    return roots


def _windows_temp():
    buf = c.create_unicode_buffer(32768)
    n = c.windll.kernel32.GetTempPathW(len(buf), buf)
    _require(0 < n < len(buf), "temp_unknown")
    return Path(buf.value)


def _separate(root, other):
    _require(other.is_absolute() and re.fullmatch(r"[A-Za-z]:", other.drive),
             "location_unknown")
    for candidate in (other, other.resolve(strict=True)):
        _require(not (root.is_relative_to(candidate) or candidate.is_relative_to(root)),
                 "location_overlap")


def _check_location(root):
    _separate(root, _REPOSITORY)
    _separate(root, _windows_temp())
    for key in ("TEMP", "TMP", "TMPDIR"):
        if os.environ.get(key):
            _separate(root, Path(os.environ[key]))
    _separate(root, Path(os.environ["SystemRoot"]) / "Temp")
    roots = _sync_roots()
    _require(bool(roots), "sync_unknown")
    for location in roots:
        _separate(root, Path(location))


def _verify_handle(handle, expected, directory):
    tag = (w.DWORD * 2)()  # FileAttributeTagInfo
    _require(_get_info(handle, 9, tag, c.sizeof(tag)), "location_unknown")
    # Reject reparse points and offline/recall placeholders even without a tag.
    _require(not tag[0] & (0x400 | 0x1000 | 0x40000 | 0x400000)
             and bool(tag[0] & 0x10) == directory, "redirected")
    buf = c.create_unicode_buffer(32768)
    n = _final(handle, buf, len(buf), 0)
    _require(0 < n < len(buf) and buf.value.startswith("\\\\?\\")
             and Path(buf.value[4:]) == expected, "redirected")


def _lock_root(stack):
    root = _local_app_data() / "LearnoraAI"
    # Open each component itself, without following reparse points. Omit
    # FILE_SHARE_DELETE so components cannot be renamed during this lease.
    for path in [*reversed(root.parents), root]:
        handle = _open(str(path), 0x80 | (_READ_CONTROL if path == root else 0),
                       3, None, 3, _DIRECTORY | _OPEN_REPARSE, None)
        _require(handle != _INVALID, "root_unavailable")
        stack.callback(_close, handle)
        _verify_handle(handle, path, True)
    _check_acl(handle, True)
    _check_location(root)
    return root


@contextmanager
def checked_root():
    """Keep directory handles live for one operation. Never cache the path."""
    with ExitStack() as stack:
        try:
            root = _lock_root(stack)
        except StorageDenied:
            raise
        except Exception:
            raise StorageDenied("verification_failed") from None
        yield root


def _single_file(stack, path, create=False):
    """Pin one direct child against rename/deletion. Never follow a reparse point."""
    handle = _open(str(path), _READ_CONTROL | 0x80, 3, None,
                   1 if create else 3, _OPEN_REPARSE, None)
    _require(handle != _INVALID, "file_unavailable")
    stack.callback(_close, handle)
    _verify_handle(handle, path, False)
    _check_acl(handle, False)
    # FILE_STANDARD_INFO.NumberOfLinks follows two LARGE_INTEGER fields.
    info = (w.DWORD * 6)()
    _require(_get_info(handle, 1, info, c.sizeof(info)) and info[4] == 1,
             "link_unsafe")


def _exists(path):
    # Path.exists() can collapse access failures into absence.
    try:
        path.lstat()
    except FileNotFoundError:
        return False
    return True


@contextmanager
def database_file(name, *, create=False):
    """Verify a fixed database family before SQLite opens it, including recovery."""
    with checked_root() as root, ExitStack() as stack:
        try:
            _require(isinstance(name, str) and re.fullmatch(
                r"(?:learnora|m2-[0-9a-f]{32}|init-[0-9a-f]{32})\.sqlite3", name),
                "invalid_identifier")
            _require(not create or name.startswith("init-"), "invalid_identifier")
            path = root / name
            for suffix in ("-wal", "-shm"):
                _require(not _exists(root / (name + suffix)), "unexpected_sidecar")
            journal = root / (name + "-journal")
            if _exists(journal):
                _require(not create and _exists(path), "orphan_journal")
                # SQLite needs delete access to its own journal during recovery.
                with ExitStack() as transient:
                    _single_file(transient, journal)
            if create or _exists(path):
                _single_file(stack, path, create)
            else:
                path = None
        except StorageDenied:
            raise
        except Exception:
            raise StorageDenied("verification_failed") from None
        yield path


def _create(root, identifier):
    _require(isinstance(identifier, str) and re.fullmatch("[0-9a-f]{32}", identifier),
             "invalid_identifier")
    path = root / ("stage-" + identifier + ".tmp")
    # CREATE_NEW, no sharing, DELETE_ON_CLOSE. Never reopen or unlink by name.
    handle = _open(str(path), 0xC0010000, 0, None, 1,
                   _OPEN_REPARSE | _DELETE_ON_CLOSE, None)
    _require(handle != _INVALID, "create_denied")
    try:
        _verify_handle(handle, path, False)
        _check_acl(handle, False)
        fd = msvcrt.open_osfhandle(handle, os.O_RDWR | os.O_BINARY)
    except BaseException:
        _close(handle)
        raise
    try:
        return os.fdopen(fd, "w+b", buffering=0)
    except BaseException:
        os.close(fd)
        raise


@contextmanager
def scratch(identifier=None):
    """Lease one new transient file. Optional ID is an internal operation UUID hex."""
    with checked_root() as root:
        try:
            stream = _create(root, uuid.uuid4().hex if identifier is None else identifier)
        except StorageDenied:
            raise
        except Exception:
            raise StorageDenied("create_denied") from None
        try:
            yield stream
        finally:
            try:
                stream.close()
            except OSError:
                raise StorageDenied("cleanup_failed") from None
