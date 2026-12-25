"""
The tray's update, only when the user clicks (docs/install.md, "Updates"): the latest
GitHub release, then its installer, run without a window.
"""

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import urllib.request
from dataclasses import dataclass

from database.config import app_version

LATEST_RELEASE_URL = (
    "https://api.github.com/repos/guinatore/game_tracker/releases/latest"
)
REQUEST_TIMEOUT_SECONDS = 30
# A release's installer is "GameTrackerSetup-0.2.0.exe". Must match OutputBaseFilename in
# installer/game_tracker.iss.
INSTALLER_NAME = "GameTrackerSetup"
# A fixed name: each update replaces the previous installer.
INSTALLER_PATH = os.path.join(tempfile.gettempdir(), f"{INSTALLER_NAME}.exe")
# Inno Setup's switches: no window, no question, no restart.
INSTALLER_ARGS = ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"]
# Detached, the installer outlives the poller's task, which it stops (docs/install.md).
DETACHED = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP


@dataclass
class Release:
    version: str  # "0.2.0"
    installer_url: str
    # The installer's SHA-256, computed by GitHub at its upload, e.g. "sha256:8a5a…".
    installer_digest: str


def _open(url: str):
    # GitHub's API refuses a request without a User-Agent.
    request = urllib.request.Request(url, headers={"User-Agent": "game-tracker"})
    return urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS)


def _version_key(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def newer_release() -> Release | None:
    """
    The latest release, if it is newer than the running code. Raises when GitHub can't
    be read, or when the release has no installer.
    """
    with _open(LATEST_RELEASE_URL) as response:
        release = json.load(response)
    version = release["tag_name"].removeprefix("v")
    if _version_key(version) <= _version_key(app_version()):
        return None
    installer_name = f"{INSTALLER_NAME}-{version}.exe"
    for asset in release["assets"]:
        if asset["name"] == installer_name:
            return Release(version, asset["browser_download_url"], asset["digest"])
    raise ValueError(f"Release {release['tag_name']} has no {installer_name}")


def install(release: Release):
    """
    Download the release's installer, check it against GitHub's SHA-256, and start it.
    It stops this poller, replaces the files, then starts the new version's tasks.
    """
    with _open(release.installer_url) as response, open(INSTALLER_PATH, "wb") as file:
        shutil.copyfileobj(response, file)
    # A damaged download, or a file changed on its way (docs/install.md, "Updates").
    with open(INSTALLER_PATH, "rb") as file:
        digest = "sha256:" + hashlib.file_digest(file, "sha256").hexdigest()
    if digest != release.installer_digest:
        raise ValueError(
            f"The installer's {digest} isn't GitHub's {release.installer_digest}"
        )
    subprocess.Popen([INSTALLER_PATH, *INSTALLER_ARGS], creationflags=DETACHED)
