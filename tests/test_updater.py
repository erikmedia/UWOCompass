import hashlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import updater  # noqa: E402

NEW = b"new app" * 40000


def release(**changes):
    values = {"version": "1.2.0", "url": "https://example.invalid/app", "size": len(NEW),
              "sha256": hashlib.sha256(NEW).hexdigest(), "page": "https://example.invalid"}
    values.update(changes)
    return values


class UpdaterTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.app = Path(folder.name, "UWOCompass.exe")
        self.app.write_bytes(b"old app")

    def test_versions_compare_by_number(self):
        self.assertGreater(updater.numbers("v1.10.0"), updater.numbers("1.9.9"))

    def test_reads_the_release_and_needs_a_checksum(self):
        for digest, url in (("sha256:abc", "https://x/a"), (None, "")):
            reply = {"tag_name": "v2.0.0", "assets": [
                {"name": updater.ASSET, "browser_download_url": "https://x/a", "size": 3, "digest": digest}]}
            with mock.patch.object(updater, "_open", return_value=io.BytesIO(json.dumps(reply).encode())):
                got = updater.latest("a/b")
            self.assertEqual((got["version"], got["url"]), ("2.0.0", url))

    def test_only_secure_addresses(self):
        with self.assertRaises(ValueError):
            updater._open("http://example.invalid")

    def test_refuses_a_redirect_to_an_insecure_address(self):
        handler = updater._SecureRedirects()
        with self.assertRaises(ValueError):
            handler.redirect_request(None, None, 302, "Found", {}, "http://example.invalid/app")

    def test_each_app_downloads_into_its_own_file(self):
        other = self.app.with_name("UWOCompass.exe.1.new")  # another app's download, or a crash leftover
        other.write_bytes(b"half")
        with mock.patch.object(updater, "_open", return_value=io.BytesIO(NEW)):
            new = updater.download(release(), self.app)
        self.assertNotEqual(new, other)
        self.assertEqual(other.read_bytes(), b"half")
        updater.clean_up(self.app)
        self.assertEqual(os.listdir(self.app.parent), ["UWOCompass.exe"])

    def test_download_checks_and_replaces(self):
        with mock.patch.object(updater, "_open", return_value=io.BytesIO(NEW)):
            new = updater.download(release(), self.app)
        self.assertEqual(self.app.read_bytes(), b"old app")
        updater.install(new, self.app)
        self.assertEqual(self.app.read_bytes(), NEW)
        updater.clean_up(self.app)
        self.assertEqual(os.listdir(self.app.parent), ["UWOCompass.exe"])

    def test_bad_or_cancelled_download_changes_nothing(self):
        for changes, progress in ((dict(sha256="0" * 64), None), (dict(size=3), None), ({}, lambda percent: False)):
            with mock.patch.object(updater, "_open", return_value=io.BytesIO(NEW)):
                with self.assertRaises((ValueError, InterruptedError)):
                    updater.download(release(**changes), self.app, *([progress] if progress else []))
            self.assertEqual(os.listdir(self.app.parent), ["UWOCompass.exe"])

    def test_windows_swap_keeps_the_old_app_if_it_fails(self):
        with mock.patch.object(updater.sys, "platform", "win32"):
            with self.assertRaises(OSError):
                updater.install(self.app.with_name("missing"), self.app)
        self.assertEqual(self.app.read_bytes(), b"old app")


if __name__ == "__main__":
    unittest.main()
