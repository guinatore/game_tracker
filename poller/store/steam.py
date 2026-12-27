"""
Read a Steam game's app id and name from the manifest Steam keeps for it.

See docs/apps.md, "Steam".
"""

import glob
import logging
import os
import re

from poller.store.store_app import StoreApp

logger = logging.getLogger(__name__)

# app.store of a game Steam installed.
STORE = "steam"
# Where Steam installs a game: <library>\steamapps\common\<install folder>\...
GAME_PATH = re.compile(
    r"^(?P<steamapps>.+\\steamapps)\\common\\(?P<installdir>[^\\]+)\\",
    re.IGNORECASE,
)
# The fields read from a manifest, one per line: "name"<tabs>"Hollow Knight". Keys
# in any case: an older client may have written "AppID" (docs/apps.md).
MANIFEST_FIELD = re.compile(
    r'^\s*"(appid|name|installdir)"\s+"(.*)"$', re.MULTILINE | re.IGNORECASE
)


def read_app(exe_path: str) -> StoreApp | None:
    """
    The game's Steam app id and its name there, the one its store page shows, for an
    exe Steam installed: "367520" and "Hollow Knight" for hollow_knight.exe, whose exe
    has no name. None for other exes.

    1. The exe's path gives its library and install folder:
       C:\\...\\steamapps\\common\\Hollow Knight\\hollow_knight.exe.
    2. Each appmanifest_<app id>.acf in that steamapps folder describes one
       installed game: "name" "Hollow Knight", "installdir" "Hollow Knight". The id
       and the name come from the first one, by file name, with the exe's folder as
       its installdir.
    """
    match = GAME_PATH.match(exe_path)
    if match is None:
        return None
    manifests = glob.glob(os.path.join(match["steamapps"], "appmanifest_*.acf"))
    try:
        for manifest in sorted(manifests):
            with open(manifest, encoding="utf-8") as file:
                text = file.read()
            fields = {}
            # A key's first line is the game's: a later one sits in a nested block.
            for key, value in MANIFEST_FIELD.findall(text):
                fields.setdefault(key.lower(), value)
            if fields.get("installdir", "").lower() == match["installdir"].lower():
                return StoreApp(
                    store=STORE,
                    app_id=fields.get("appid"),
                    name=fields.get("name"),
                    icon_png=None,
                )
    except (OSError, UnicodeDecodeError) as error:
        logger.warning(f"Could not read the Steam manifests of {exe_path}: {error}")
    else:
        # A game's files can outlive its manifest, or Steam changed the format.
        logger.warning(
            f"No Steam manifest in {match['steamapps']} installs"
            f" {match['installdir']!r}, for {exe_path}"
        )
    return None
