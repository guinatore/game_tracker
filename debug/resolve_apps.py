"""
Resolve the name and icon of every app open in Alt+Tab, with the time each took.

Reads windows and exe files only: no database, safe while the poller runs.

Run from the project root:
    python -m debug.resolve_apps
    python -m debug.resolve_apps --icons-dir icons    # also save each icon as <exe name>.png
"""

import argparse
import os
import time

from poller.app_resolver import AppResolver
from poller.win_api import get_alt_tab_windows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("--icons-dir", help="save each icon there as <exe name>.png")
    args = parser.parse_args()
    if args.icons_dir:
        os.makedirs(args.icons_dir, exist_ok=True)

    exes = sorted({window.process.exe() for window in get_alt_tab_windows()})
    # Several exe paths can share an exe name: that's the merge docs/apps.md describes.
    for exe in exes:
        resolver = AppResolver(exe)
        # Each part on its own, to time it: resolve() would read both at once.
        start = time.perf_counter()
        name = resolver.name()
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
        if icon and args.icons_dir:
            with open(os.path.join(args.icons_dir, f"{exe_name}.png"), "wb") as file:
                file.write(icon)


if __name__ == "__main__":
    main()
