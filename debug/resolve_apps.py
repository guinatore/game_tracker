"""
Resolve the name and icon of every app open in Alt+Tab, with the time each took.

Reads windows and exe files only: no database, safe while the poller runs.

Run from the project root:
    python -m debug.resolve_apps
    python -m debug.resolve_apps --icons    # also save each icon, see ICONS_DIR
"""

import argparse
import os
import tempfile
import time

from poller.app_resolver import AppResolver
from poller.store import steam
from poller.win_api import get_alt_tab_windows

# Where --icons saves them, as <exe name>.png: a temp folder, overwritten at each run.
ICONS_DIR = os.path.join(tempfile.gettempdir(), "game-tracker-icons")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument(
        "--icons", action="store_true", help=f"save each icon in {ICONS_DIR}"
    )
    args = parser.parse_args()
    if args.icons:
        os.makedirs(ICONS_DIR, exist_ok=True)

    exes = sorted({window.process.exe() for window in get_alt_tab_windows()})
    # Several exe paths can share an exe name: that's the merge docs/apps.md describes.
    for exe in exes:
        resolver = AppResolver(exe)
        # Each part on its own, to time it: resolve() would read both at once.
        start = time.perf_counter()
        _, steam_name = steam.read_app(exe) or (None, None)
        name = steam_name or resolver.exe_version_info_name()
        named = time.perf_counter()
        icon = resolver.icon_png()
        done = time.perf_counter()

        exe_name = resolver.exe_name
        icon_text = f"{len(icon)} B" if icon else "none"
        print(
            f"{exe_name:<28} name {(named - start) * 1000:5.1f} ms  "
            f"icon {(done - named) * 1000:5.1f} ms  {icon_text:<8} {name!r}\n"
            f"{'':<28} {exe}"
        )
        if icon and args.icons:
            with open(os.path.join(ICONS_DIR, f"{exe_name}.png"), "wb") as file:
                file.write(icon)


if __name__ == "__main__":
    main()
