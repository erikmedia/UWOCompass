"""One-click updates from the public GitHub releases. Nothing is downloaded unless the player asks."""
import hashlib
import json
import os
import ssl
import subprocess
import sys
import threading
from pathlib import Path
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener

from PySide6.QtCore import QObject, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QMessageBox, QProgressDialog

ASSET = "UWOCompass.exe" if sys.platform == "win32" else "UWOCompass-x86_64.AppImage"
# The AppImage's OpenSSL only knows where Ubuntu keeps its certificates.
CA_FILES = ("/etc/ssl/certs/ca-certificates.crt", "/etc/pki/tls/certs/ca-bundle.crt", "/etc/ssl/ca-bundle.pem",
            "/etc/ssl/cert.pem")


class _SecureRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.startswith("https://"):
            raise ValueError("redirected to an address that is not secure")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open(url):
    if not url.startswith("https://"):
        raise ValueError("not a secure address")
    context = ssl.create_default_context()
    if sys.platform.startswith("linux"):
        for path in CA_FILES:
            if os.path.exists(path):
                context.load_verify_locations(path)
                break
    opener = build_opener(HTTPSHandler(context=context), _SecureRedirects)
    return opener.open(Request(url, headers={"User-Agent": "UWOCompass"}), timeout=20)


def numbers(version):
    """'v1.10.0' -> (1, 10, 0), so that 1.10 is newer than 1.9."""
    return tuple(int(part) for part in version.lstrip("v").split("."))


def latest(repo):
    """The newest release: {version, url, size, sha256, page}. url is "" if it cannot be installed."""
    with _open("https://api.github.com/repos/{}/releases/latest".format(repo)) as reply:
        data = json.load(reply)
    asset = next((a for a in data.get("assets", []) if a.get("name") == ASSET), {})
    kind, _, digest = str(asset.get("digest") or "").partition(":")
    checked = kind == "sha256" and digest
    return {"version": data["tag_name"].lstrip("v"),
            "url": asset["browser_download_url"] if checked else "",  # never install what we cannot check
            "size": asset.get("size", 0), "sha256": digest,
            "page": "https://github.com/{}/releases/latest".format(repo)}


def target():
    """The file the player runs, or None when running from source."""
    if not getattr(sys, "frozen", False):
        return None
    return Path(os.environ.get("APPIMAGE") or sys.executable).resolve()


def download(release, app_file, progress=lambda percent: True):
    """Fetch the new app next to the old one and check it. progress() returning False cancels."""
    # One file per running app: two apps updating at once must not write into the same file.
    new = app_file.with_name("{}.{}.new".format(app_file.name, os.getpid()))
    try:
        digest, done = hashlib.sha256(), 0
        with _open(release["url"]) as reply, open(new, "wb") as out:
            while True:
                block = reply.read(1 << 16)
                if not block:
                    break
                out.write(block)
                digest.update(block)
                done += len(block)
                if not progress(min(99, done * 100 // max(1, release["size"]))):
                    raise InterruptedError("cancelled")
        if done != release["size"] or digest.hexdigest() != release["sha256"]:
            raise ValueError("the download does not match the release")
        new.chmod(0o755)
        return new
    except BaseException:
        new.unlink(missing_ok=True)
        raise


def install(new, app_file):
    """Put the new app where the old one is."""
    if sys.platform != "win32":
        os.replace(new, app_file)
        return
    old = app_file.with_name(app_file.name + ".old")  # Windows lets a running exe be renamed, not replaced
    os.replace(app_file, old)
    try:
        os.replace(new, app_file)
    except OSError:
        os.replace(old, app_file)
        raise


def clean_up(app_file):
    """Remove what an earlier update left behind."""
    try:
        left = [p for p in app_file.parent.iterdir()
                if p.name.startswith(app_file.name + ".") and p.name.endswith(".new")]
    except OSError:
        left = []
    for path in [app_file.with_name(app_file.name + ".old")] + left:
        try:
            path.unlink(missing_ok=True)
        except OSError:  # the old app may still be closing; next time
            pass


def restart(app_file):
    env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")  # a new app, not a child of this one
    for name in ("QT_PLUGIN_PATH", "QML2_IMPORT_PATH"):
        env.pop(name, None)
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.kernel32.SetDllDirectoryW(None)
    subprocess.Popen([str(app_file)], env=env, cwd=str(app_file.parent))


class Updater(QObject):
    """Asks GitHub in the background, then offers the update."""

    checked = Signal(object, bool)  # release or an error string; True if the player asked
    status = Signal(str)
    _progress = Signal(int)
    _downloaded = Signal(object)  # Path of the new app, or an Exception

    def __init__(self, window, version, repo):
        super().__init__(window)
        self.window, self.version, self.repo = window, version, repo
        self.busy, self.cancelled, self.dialog = False, False, None
        self.checked.connect(self._offer)
        self._progress.connect(lambda percent: self.dialog and self.dialog.setValue(percent))
        self._downloaded.connect(self._finish)

    def check(self, asked=True):
        if self.busy:
            return
        self.busy = True
        if asked:
            self.status.emit("Checking…")

        def work():
            try:
                result = latest(self.repo)
            except Exception as e:  # offline, rate limit, odd reply
                result = str(e)
            self.checked.emit(result, asked)

        threading.Thread(target=work, daemon=True).start()

    def _offer(self, release, asked):
        self.busy = False
        try:
            newer = isinstance(release, dict) and numbers(release["version"]) > numbers(self.version)
        except ValueError:
            release, newer = "unreadable version number", False
        if not newer:  # silent at startup
            if asked:
                self.status.emit("Could not check: {}".format(release) if isinstance(release, str)
                                 else "You have the latest version.")
            return
        self.status.emit("Version {} is available.".format(release["version"]))
        app_file = target()
        can_install = bool(release["url"]) and app_file is not None and os.access(app_file.parent, os.W_OK)
        box = QMessageBox(QMessageBox.Information, "Update available",
                          "UWOCompass {} is available. You have {}.".format(release["version"], self.version),
                          parent=self.window)
        box.setTextFormat(Qt.PlainText)
        yes = box.addButton("Update now" if can_install else "Open download page", QMessageBox.AcceptRole)
        box.addButton("Later", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is not yes:
            return
        if can_install:
            self._download(release, app_file)
        else:
            QDesktopServices.openUrl(QUrl(release["page"]))

    def _download(self, release, app_file):
        self.busy, self.cancelled, self.release, self.app_file = True, False, release, app_file
        self.dialog = QProgressDialog("Downloading the update…", "Cancel", 0, 100, self.window)
        self.dialog.setWindowTitle("UWOCompass")
        self.dialog.setWindowModality(Qt.WindowModal)
        self.dialog.setAutoClose(False)
        self.dialog.setAutoReset(False)
        self.dialog.canceled.connect(lambda: setattr(self, "cancelled", True))
        self.dialog.show()

        def progress(percent):
            self._progress.emit(percent)
            return not self.cancelled

        def work():
            try:
                result = download(release, app_file, progress)
            except Exception as e:
                result = e
            self._downloaded.emit(result)

        threading.Thread(target=work, daemon=True).start()

    def _finish(self, result):
        self.busy = False
        dialog, self.dialog = self.dialog, None
        if dialog:
            dialog.hide()
            dialog.deleteLater()
        if self.cancelled:
            if isinstance(result, Path):
                result.unlink(missing_ok=True)
            self.status.emit("Update cancelled.")
            return
        try:
            if isinstance(result, Exception):
                raise result
            install(result, self.app_file)
            restart(self.app_file)
        except Exception as e:
            self.status.emit("Update failed: {}".format(e))
            box = QMessageBox(QMessageBox.Warning, "Update failed",
                              "{}\n\nYou can download it from {}".format(e, self.release["page"]),
                              parent=self.window)
            box.setTextFormat(Qt.PlainText)
            box.setTextInteractionFlags(Qt.TextSelectableByMouse)
            box.exec()
            return
        self.window.close()  # saves settings; the new app is already starting
