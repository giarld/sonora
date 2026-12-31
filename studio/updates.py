"""Check Sonora's public releases and stage a verified installer on request."""

import hashlib
import json
import os
import platform
import re
import ssl
import subprocess
import threading
from dataclasses import dataclass
from http.client import HTTPException
from tempfile import NamedTemporaryFile
from urllib.request import Request, urlopen

from . import MAC, VERSION, WINDOWS
from .i18n import t

REPO = "giarld/sonora"
GITHUB = f"https://github.com/{REPO}"
LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"


@dataclass(frozen=True)
class Release:
    tag: str
    filename: str = ""
    size: int = 0
    sha256: str = ""

    def verified(self, path):
        if path.is_symlink() or not path.is_file() or path.stat().st_size != self.size:
            return False
        with path.open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest() == self.sha256


def installer_name():
    machine = platform.machine().lower()
    if MAC and machine == "arm64":
        return "Sonora-macOS-arm64.dmg"
    if WINDOWS and machine in ("amd64", "x86_64"):
        return "Sonora-Windows-x64.msi"
    return None


def _open(request, timeout):
    context = ssl.create_default_context()
    # A frozen Python may still look for the build machine's OpenSSL CA file.
    if MAC and not context.get_ca_certs():
        context.load_verify_locations("/etc/ssl/cert.pem")
    return urlopen(request, timeout=timeout, context=context)


def latest_release():
    request = Request(LATEST, headers={"Accept": "application/vnd.github+json", "User-Agent": "Sonora"})
    with _open(request, timeout=8) as response:
        data = json.loads(response.read(1024 * 1024))
    if not isinstance(data, dict):
        raise TypeError("Invalid release")
    if data.get("draft") or data.get("prerelease"):
        return None
    tag = data.get("tag_name")
    match = re.fullmatch(r"v?([0-9]+)\.([0-9]+)\.([0-9]+)", tag) if isinstance(tag, str) else None
    if not match:
        raise ValueError("Invalid release tag")
    if tuple(map(int, match.groups())) <= tuple(map(int, VERSION.split("."))):
        return None

    # Only use known filenames. Never open a URL or local path supplied by the web view or API.
    name = installer_name()
    for asset in data.get("assets") or []:
        if not name or not isinstance(asset, dict) or asset.get("name") != name:
            continue
        size, digest = asset.get("size"), asset.get("digest")
        if (
            type(size) is int
            and size > 0
            and isinstance(digest, str)
            and re.fullmatch(r"sha256:[0-9a-f]{64}", digest)
        ):
            return Release(tag, name, size, digest.removeprefix("sha256:"))
    # The release page is still useful for source builds and older assets without a digest.
    return Release(tag)


class Updater:
    def __init__(self, home):
        self.folder = home / "cache" / "updates"
        self.release = None
        self.downloaded = 0
        self.cancelled = threading.Event()
        self._lock = threading.Lock()

    def check(self):
        with self._lock:
            try:
                self.release = latest_release()
            except (OSError, HTTPException, ValueError, TypeError):
                self.release = None
                return {"status": "failed"}
            if not self.release:
                return {"status": "current"}
            return {
                "status": "available",
                "tag": self.release.tag,
                "filename": self.release.filename,
                "size": self.release.size,
            }

    def _installer(self, tag):
        release = self.release
        if not release or release.tag != tag or not release.filename:
            raise ValueError(t("请重新检查更新", "Check for updates again."))
        return release, self.folder / release.filename

    def download(self, tag):
        with self._lock:
            release, path = self._installer(tag)
            self.downloaded = 0
            self.cancelled.clear()
            if release.verified(path):
                self.downloaded = release.size
                return not self.cancelled.is_set()
            url = f"{GITHUB}/releases/download/{release.tag}/{release.filename}"
            self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            digest = hashlib.sha256()
            with NamedTemporaryFile(dir=self.folder, delete_on_close=False) as output:
                try:
                    with _open(url, timeout=15) as response:
                        while not self.cancelled.is_set():
                            chunk = response.read(256 * 1024)
                            if not chunk:
                                break
                            if self.downloaded + len(chunk) > release.size:
                                raise ValueError(t("安装包大小不符", "Unexpected installer size."))
                            output.write(chunk)
                            digest.update(chunk)
                            self.downloaded += len(chunk)
                except (OSError, HTTPException) as exc:
                    if not self.cancelled.is_set():
                        raise RuntimeError(t("下载失败，请重试", "Download failed. Try again.")) from exc
                if self.cancelled.is_set():
                    return False
                if self.downloaded != release.size or digest.hexdigest() != release.sha256:
                    raise ValueError(
                        t("安装包校验失败，请重新下载", "Verification failed. Download again.")
                    )
                output.close()
                os.replace(output.name, path)
            return True

    def open_installer(self, tag):
        with self._lock:
            release, path = self._installer(tag)
            # Recheck the file in case it changed while the user kept working.
            if not release.verified(path):
                return False
            try:
                if MAC:
                    subprocess.run(["/usr/bin/open", str(path)], timeout=15, check=True)
                elif WINDOWS:
                    os.startfile(path)
            except (OSError, subprocess.SubprocessError) as exc:
                raise RuntimeError(t("无法打开安装包", "Couldn’t open the installer.")) from exc
            return True
