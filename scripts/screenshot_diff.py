"""
Screenshot the frontend's pages on two running frontends and diff them pixel by pixel,
to check that a change looks the same (or what it changed), e.g. the dev frontend of
main on :5173 against a branch's on :5175.

    python -m scripts.screenshot_diff 5173 5175
    python -m scripts.screenshot_diff 5173 5175 dashboard --hover dashboard:420,700
    python -m scripts.screenshot_diff 5173 5175 dashboard --click dashboard:450,53

--click comes first: the period isn't in the URL, so a click on "7 days" (450,53 at
the default size) chooses it before the page's screenshots and hovers.

Drives a headless browser (headless_browser.py) and diffs with Pillow
(requirements.txt). Prints, per page, how many pixels differ and their bounding box, and
saves both screenshots and the diff (differing pixels in red over the second one) to
--out. By default, a temp folder per pair of ports (game-tracker-screenshots\5173-5175),
with the same file names at each run: a run replaces the previous one's on the same
ports, and runs on other ports don't touch them.

Live data moves between the two screenshots: the running session's timer, today's
totals and last spans, the cat. Differences there are expected.
"""

import argparse
import tempfile
from pathlib import Path

from PIL import Image, ImageChops

from scripts.headless_browser import PAGES, Page, launched_browser


def diff(first: Path, second: Path, out: Path) -> str:
    a, b = Image.open(first).convert("RGB"), Image.open(second).convert("RGB")
    if a.size != b.size:
        return f"sizes differ, {a.size} vs {b.size}"
    mask = (
        ImageChops.difference(a, b)
        .convert("L")
        .point(lambda value: 255 if value else 0)
    )
    changed = sum(1 for value in mask.get_flattened_data() if value)
    Image.composite(Image.new("RGB", b.size, (255, 0, 0)), b, mask).save(out)
    return f"{changed} pixels differ, box {mask.getbbox()}"


def _points_by_page(specs: list[str]) -> dict[str, list[tuple[int, int]]]:
    """["dashboard:420,700", ...] → {"dashboard": [(420, 700), ...]}, in order."""
    points: dict[str, list[tuple[int, int]]] = {}
    for spec in specs:
        page, point = spec.split(":")
        points.setdefault(page, []).append(tuple(map(int, point.split(","))))
    return points


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("first_port", type=int, help="Port of the reference frontend.")
    parser.add_argument(
        "second_port", type=int, help="Port of the frontend to compare."
    )
    parser.add_argument(
        "pages",
        nargs="*",
        default=list(PAGES),
        help=f"Among {', '.join(PAGES)}. Default: all.",
    )
    parser.add_argument(
        "--hover",
        action="append",
        default=[],
        metavar="PAGE:X,Y",
        help="Also screenshot PAGE with the mouse at X,Y (a tooltip). Repeatable.",
    )
    parser.add_argument(
        "--click",
        action="append",
        default=[],
        metavar="PAGE:X,Y",
        help="Click PAGE at X,Y before its screenshots (a period). Repeatable, in order.",
    )
    parser.add_argument(
        "--out",
        type=Path,
        help="Where the PNGs go. Default: a temp folder per pair of ports.",
    )
    parser.add_argument("--size", default="1400x1000", help="Viewport, WIDTHxHEIGHT.")
    parser.add_argument(
        "--browser", default=None, help="Edge or Chrome executable. Default: found."
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Print each API request and its time.",
    )
    args = parser.parse_args()

    if unknown := set(args.pages) - set(PAGES):
        parser.error(
            f"unknown pages {sorted(unknown)}, choose among {', '.join(PAGES)}"
        )
    width, height = map(int, args.size.split("x"))
    hovers, clicks = _points_by_page(args.hover), _points_by_page(args.click)
    args.out = args.out or (
        Path(tempfile.gettempdir())
        / "game-tracker-screenshots"
        / f"{args.first_port}-{args.second_port}"
    )
    args.out.mkdir(parents=True, exist_ok=True)

    with launched_browser(args.browser) as devtools_port:
        for name in args.pages:
            shots = [(name, None)] + [
                (f"{name}_hover{i + 1}", point)
                for i, point in enumerate(hovers.get(name, []))
            ]
            files: dict[str, list[Path]] = {shot: [] for shot, _ in shots}
            # The two frontends one after the other, page by page: as little live data
            # as possible moves in between.
            for label, port in (
                ("first", args.first_port),
                ("second", args.second_port),
            ):
                if args.verbose:
                    print(f"{name} on :{port}")
                with Page(devtools_port, width, height, args.verbose) as page:
                    page.open(f"http://localhost:{port}/{PAGES[name]}")
                    for point in clicks.get(name, []):
                        page.click(*point)
                    for shot, point in shots:
                        if point:
                            page.hover(*point)
                        file = args.out / f"{shot}_{label}.png"
                        page.screenshot(file)
                        files[shot].append(file)
            for shot, (first, second) in files.items():
                print(f"{shot}: {diff(first, second, args.out / f'{shot}_diff.png')}")
        print(f"Screenshots and diffs in {args.out}")


if __name__ == "__main__":
    main()
