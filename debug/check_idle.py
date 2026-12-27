"""
Watch what the poller's idle detection sees, without touching the database.

Each tick prints the foreground app, the seconds since the last input, and
is_idle computed as GameSession.update does, with a short threshold.
Leave the mouse and keyboard alone: the seconds should climb steadily. A drop
you did not cause is an input Windows received from something else (a mouse
jiggler, a controller, an app calling SendInput, a noisy mouse sensor).

Run from the project root:
    python -m debug.check_idle
    python -m debug.check_idle --threshold 10 --interval 1
"""

import argparse
import datetime as dt
import os
import time

from poller.win_api import get_alt_tab_windows, get_seconds_since_input


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("--threshold", type=float, default=10, help="idle after this many seconds (real: 300)")
    parser.add_argument("--interval", type=float, default=1, help="seconds between ticks (real: 5)")
    args = parser.parse_args()

    previous = None
    while True:
        seconds_since_input = get_seconds_since_input()
        foreground = next((p for p in get_alt_tab_windows() if p.is_foreground), None)
        is_foreground = foreground is not None
        # Same rule as GameSession.update.
        is_idle = is_foreground and seconds_since_input >= args.threshold

        # An input between two ticks resets the counter below where it would be.
        reset = previous is not None and seconds_since_input < previous
        name = os.path.basename(foreground.exe_path) if foreground else "(no tracked window in front)"
        print(
            f"{dt.datetime.now():%H:%M:%S}  {name:<30}  "
            f"since input: {seconds_since_input:7.1f} s  is_idle: {int(is_idle)}"
            + ("  <- input" if reset else "")
        )
        previous = seconds_since_input
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
