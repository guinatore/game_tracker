"""
Read a Steam game's app id and name from the manifest Steam keeps for it.

See docs/apps.md, "Steam".
"""

import glob
import logging
import os
import re

logger = logging.getLogger(__name__)

# app.store of a game Steam installed.
STORE = "steam"
# Where Steam installs a game: <library>\steamapps\common\<install folder>\...
GAME_PATH = re.compile(
    r"^(?P<steamapps>.+\\steamapps)\\common\\(?P<installdir>[^\\]+)\\",
    re.IGNORECASE,
)
# The fields read from a manifest, one per line: "name"<tabs>"Hollow Knight".
MANIFEST_FIELD = re.compile(r'^\s*"(appid|name|installdir)"\s+"(.*)"$', re.MULTILINE)


def read_app(exe_path: str) -> tuple[str | None, str | None] | None:
    """
    The game's Steam app id and its name there, the one its store page shows, for an
    exe Steam installed: ("367520", "Hollow Knight") for hollow_knight.exe, whose exe
    has no name. None for other exes.

    1. The exe's path gives its library and install folder:
       C:\\...\\steamapps\\common\\Hollow Knight\\hollow_knight.exe.
    2. Each appmanifest_<app id>.acf in that steamapps folder describes one
       installed game: "name" "Hollow Knight", "installdir" "Hollow Knight". The
       first one, by file name, whose installdir is the exe's folder gives the id
       and the name.
    """
    match = GAME_PATH.match(exe_path)
    if match is None:
        return None
    manifests = glob.glob(os.path.join(match["steamapps"], "appmanifest_*.acf"))
    try:
        for manifest in sorted(manifests):
            with open(manifest, encoding="utf-8") as file:
                fields = dict(MANIFEST_FIELD.findall(file.read()))
            if fields.get("installdir", "").lower() == match["installdir"].lower():
                return fields.get("appid"), fields.get("name")
    except (OSError, UnicodeDecodeError) as error:
        logger.warning(f"Could not read the Steam manifests of {exe_path}: {error}")
    return None
