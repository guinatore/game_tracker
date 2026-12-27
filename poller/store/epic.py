"""
Read an Epic game's id and name from the manifest the Epic launcher keeps for it.

See docs/apps.md, "Epic".
"""

import glob
import json
import logging
import os

from poller.store.store_app import StoreApp

logger = logging.getLogger(__name__)

# app.store of a game Epic installed.
STORE = "epic"
# One JSON file per installed game or add-on.
MANIFESTS = os.path.join(
    os.environ.get("ProgramData", ""),
    r"Epic\EpicGamesLauncher\Data\Manifests\*.item",
)


def read_app(exe_path: str) -> StoreApp | None:
    """
    The game's Epic id and its name in the store, for an exe Epic installed:
    "Fortnite" and "Fortnite" for FortniteClient-Win64-Shipping.exe. None for other exes.

    A manifest gives the game's folder, "InstallLocation": the exe is anywhere in it. Its
    "LaunchExecutable" is often a launcher, not the exe that stays open.
    """
    for path in sorted(glob.glob(MANIFESTS)):
        try:
            with open(path, encoding="utf-8") as file:
                manifest = json.load(file)
            # An add-on has a manifest of its own, with the game's folder.
            if "addons" in manifest["AppCategories"]:
                continue
            # The final separator: "Fortnite" isn't the folder of "Fortnite 2".
            folder = os.path.join(os.path.normpath(manifest["InstallLocation"]), "")
            if os.path.normcase(exe_path).startswith(os.path.normcase(folder)):
                return StoreApp(
                    store=STORE,
                    app_id=manifest["AppName"],
                    name=manifest["DisplayName"],
                    icon_png=None,
                )
        # Skipped, not raised: the launcher can leave an empty or a broken manifest.
        except (OSError, ValueError, KeyError, TypeError) as error:
            logger.warning(f"Could not read the Epic manifest {path}: {error!r}")
    return None
