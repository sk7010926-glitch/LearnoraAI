"""Run from the project root with the existing Windows user and Python -B."""
import io
import os
import subprocess
import traceback
import unittest
import uuid
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from backend.app.storage import guard


def synthetic_id():
    return uuid.uuid4().hex


def powershell(script, **paths):
    env = dict(os.environ, **{k: str(v) for k, v in paths.items()})
    shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    subprocess.run([str(shell), "-NoProfile", "-NonInteractive", "-Command",
                    "$ErrorActionPreference='Stop';" + script], env=env, check=True,
                   capture_output=True, timeout=20)


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(os.environ["LOCALAPPDATA"]) / "LearnoraAI"

    def denied(self):
        # A rejected verification must never reach the file creation primitive.
        with patch.object(guard, "_create") as create:
            with self.assertRaises(guard.StorageDenied) as caught:
                with guard.scratch():
                    self.fail("Unexpected managed write")
            create.assert_not_called()
        return str(caught.exception)

    def fixture(self):
        # Test harness only. Never modify an existing directory or its ACL.
        with guard.checked_root() as root:
            base = root / ("guard-test-" + synthetic_id())
            base.mkdir()
            self.addCleanup(base.rmdir)
            return base

    def test_allowed_and_automatic_cleanup(self):
        identifier = synthetic_id()
        path = self.root / f"stage-{identifier}.tmp"
        with guard.checked_root() as actual:
            self.assertEqual(actual, self.root)
        with guard.scratch(identifier) as stream:
            stream.write(b"synthetic")
            stream.seek(0)
            self.assertEqual(stream.read(), b"synthetic")
            self.assertTrue(path.exists())
        self.assertFalse(path.exists())

    def test_exception_cleanup_and_collision(self):
        identifier = synthetic_id()
        path = self.root / f"stage-{identifier}.tmp"
        with self.assertRaisesRegex(RuntimeError, "^cancelled$"):
            with guard.scratch(identifier) as first:
                first.write(b"owned")
                with self.assertRaises(guard.StorageDenied):
                    with guard.scratch(identifier):
                        self.fail("Collision accepted")
                first.seek(0)
                self.assertEqual(first.read(), b"owned")
                raise RuntimeError("cancelled")
        self.assertFalse(path.exists())

    def test_unknown_sync_and_diagnostics(self):
        marker = "synthetic-sensitive-name"
        out = io.StringIO()
        with patch.object(guard, "_sync_roots", side_effect=PermissionError(marker)):
            with redirect_stdout(out), redirect_stderr(out):
                try:
                    with guard.scratch():
                        self.fail("Unexpected write")
                except guard.StorageDenied as exc:
                    self.assertEqual(str(exc), "verification_failed")
                    self.assertNotIn(marker, "".join(traceback.format_exception(exc)))
        self.assertEqual(out.getvalue(), "")
        for unknown in (None, set()):
            with patch.object(guard, "_sync_roots", return_value=unknown):
                self.assertEqual(self.denied(), "sync_unknown")

    def test_unreadable_sync_registry(self):
        with patch.object(guard.winreg, "OpenKey", side_effect=PermissionError):
            self.assertEqual(self.denied(), "verification_failed")

    def test_windows_temp_alias_or_unknown(self):
        with patch.object(guard, "_windows_temp", return_value=self.root):
            self.assertEqual(self.denied(), "location_overlap")
        with patch.object(guard, "_windows_temp", side_effect=OSError):
            self.assertEqual(self.denied(), "verification_failed")

    def test_sync_overlap_and_recheck(self):
        with guard.checked_root():
            pass
        for location in (self.root, self.root.parent, self.root / "nested", str(self.root).upper()):
            with patch.object(guard, "_sync_roots", return_value={location}):
                self.denied()

    def test_no_repository_or_temporary_fallback(self):
        with patch.object(guard, "_REPOSITORY", self.root.parent):
            self.assertEqual(self.denied(), "location_overlap")
        for name in ("TMP", "TEMP", "TMPDIR"):
            with patch.dict(os.environ, {name: str(self.root)}):
                self.assertEqual(self.denied(), "location_overlap")
        with patch.object(guard, "_local_app_data", side_effect=OSError):
            self.denied()

    def test_mismatched_known_folder(self):
        with patch.dict(os.environ, {"LOCALAPPDATA": str(guard._REPOSITORY)}):
            self.assertEqual(self.denied(), "location_mismatch")

    def test_traversal_reserved_names_and_streams(self):
        for bad in ("", ".", "..", "../x", r"..\escape", "x/y", r"C:\outside",
                    r"\\host\share", r"\\?\C:\path", "x:stream", "NUL", ". ", "a"*33,
                    "0"*32+".", "0"*32+"\x00", 42):
            with self.assertRaisesRegex(guard.StorageDenied, "^invalid_identifier$"):
                with guard.scratch(bad):
                    self.fail("Invalid identifier accepted")

    def test_missing_root_is_not_created(self):
        base = self.fixture()
        with patch.object(guard, "_local_app_data", return_value=base):
            self.assertEqual(self.denied(), "root_unavailable")
        self.assertEqual(list(base.iterdir()), [])

    def test_real_junction(self):
        base = self.fixture()
        link = base / "LearnoraAI"
        target = base / "target"
        target.mkdir()
        self.addCleanup(target.rmdir)
        powershell("New-Item -ItemType Junction -Path $env:LINK -Target $env:DEST | Out-Null",
                   LINK=link, DEST=target)
        self.addCleanup(link.rmdir)
        self.assertTrue(link.is_junction())
        with patch.object(guard, "_local_app_data", return_value=base):
            self.assertEqual(self.denied(), "redirected")
        with patch.object(guard, "_local_app_data", return_value=link):
            self.assertEqual(self.denied(), "redirected")
        self.assertEqual(list(target.iterdir()), [])

    def test_shared_acl_on_empty_synthetic_directory(self):
        base = self.fixture()
        child = base / "LearnoraAI"
        child.mkdir()
        self.addCleanup(child.rmdir)
        # Give Everyone list-only access to this empty disposable child, never the root.
        powershell("""
            $acl = Get-Acl -LiteralPath $env:CHILD
            $acl.SetAccessRuleProtection($true, $true)
            $everyone = [Security.Principal.SecurityIdentifier]::new('S-1-1-0')
            $rule = [Security.AccessControl.FileSystemAccessRule]::new($everyone,'ListDirectory','Allow')
            $acl.AddAccessRule($rule)
            Set-Acl -LiteralPath $env:CHILD -AclObject $acl
        """, CHILD=child)
        with patch.object(guard, "_local_app_data", return_value=base):
            self.assertEqual(self.denied(), "acl_shared")
        self.assertEqual(list(child.iterdir()), [])

    def test_creation_error_never_retries_elsewhere(self):
        original = guard._open
        attempts = []

        def deny_new(path, access, share, security, mode, flags, template):
            if mode == 1:
                attempts.append(Path(path).parent)
                return guard._INVALID
            return original(path, access, share, security, mode, flags, template)

        with patch.object(guard, "_open", side_effect=deny_new):
            with self.assertRaisesRegex(guard.StorageDenied, "^create_denied$"):
                with guard.scratch():
                    self.fail("Write succeeded")
        self.assertEqual(attempts, [self.root])

    def test_failed_child_acl_cleans_up(self):
        identifier = synthetic_id()
        verify = guard._check_acl

        def check(handle, directory):
            if not directory:
                raise guard.StorageDenied("acl_unknown")
            verify(handle, directory)

        with patch.object(guard, "_check_acl", side_effect=check):
            with self.assertRaisesRegex(guard.StorageDenied, "^acl_unknown$"):
                with guard.scratch(identifier):
                    self.fail("Unverified file exposed")
        self.assertFalse((self.root / f"stage-{identifier}.tmp").exists())


if __name__ == "__main__":
    unittest.main()
