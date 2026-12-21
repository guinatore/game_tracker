"""
Time a page of the frontend in headless Edge, on running frontends: its load, or
clicks in it. E.g. main's build on :8011 against a branch's on :8012.

    python -m scripts.time_page apps 8011 8012
    python -m scripts.time_page dashboard 8011 8012 --click "12 months" --click Day
    python -m scripts.time_page dashboard 8011 8012 "8012:Per Category" --click Day

Time builds (served by a server, or by `vite preview`), not Vite's dev server: it
serves each module apart, and Vue's development build.

A target is a port, or PORT:TEXT to first click the element whose text is TEXT (a
grouping). Without --click, the page's load is timed. With it, each click in turn,
from the page as it loads: the element whose text is TEXT, or its radio.

Per target and step, medians of:
- api: from the navigation or the click to the last /api/ response, without the icons
  and the event stream;
- work: the main thread's script, layout and style time (Performance.getMetrics) until
  no request has been in flight for 1.5 s, Chart.js's 1 s animation included;
- longest: the longest task over 50 ms (the longtask entries), 0 if none: what feels
  like lag.

Rounds alternate the targets, and the first round is left out: Edge compiles the
page's code during the first loads, which otherwise favours whichever target runs
last (2026-12-21: 570 ms of work run first, 301 ms run last, on the same build).
"""

import argparse
import json
import statistics
import time
from collections import defaultdict
from collections.abc import Callable

from scripts.screenshot_diff import PAGES, Page, headless_browser

LOAD = "load"
# Installed in each new document, before the page's own scripts.
LONG_TASKS = """
window.__longTasks = [];
new PerformanceObserver((list) => {
  for (const e of list.getEntries()) window.__longTasks.push([e.startTime, e.duration]);
}).observe({ type: 'longtask', buffered: true });
"""
# Returns the click's time on the page's clock.
CLICK = """
(() => {
  const element = [...document.querySelectorAll('button, label')]
    .find((e) => e.textContent.trim() === %(text)s);
  if (!element) throw new Error(`No button or label reads ${%(text)s}`);
  (element.querySelector('input') ?? element).click();
  return performance.now();
})()
"""
TIMINGS = """
(() => {
  const since = %f;
  const api = performance.getEntriesByType('resource')
    .filter((e) => e.startTime >= since && e.name.includes('/api/'))
    .filter((e) => !e.name.includes('/icon') && !e.name.includes('/events'))
    .map((e) => e.responseEnd - since);
  const tasks = window.__longTasks.filter(([start]) => start >= since);
  return { api: Math.max(0, ...api), longest: Math.max(0, ...tasks.map(([, d]) => d)) };
})()
"""
WORK_METRICS = ("ScriptDuration", "LayoutDuration", "RecalcStyleDuration")


def _evaluate(page: Page, expression: str):
    result = page.call("Runtime.evaluate", expression=expression, returnByValue=True)
    if "exceptionDetails" in result:
        raise SystemExit(result["exceptionDetails"]["exception"]["description"])
    return result["result"]["value"]


def _work_ms(page: Page) -> float:
    metrics = page.call("Performance.getMetrics")["metrics"]
    return 1000 * sum(m["value"] for m in metrics if m["name"] in WORK_METRICS)


def _timed(page: Page, start: Callable[[], float]) -> dict[str, float]:
    """
    Runs `start`, which starts the step and returns its time on the page's clock, then
    waits for the page to settle. Returns the step's timings in ms.
    """
    work_before = _work_ms(page)
    since = start()
    # The step's requests may not have started yet: settle waits QUIET_S anyway.
    page.last_activity = time.monotonic()
    page.settle()
    return {**_evaluate(page, TIMINGS % since), "work": _work_ms(page) - work_before}


def _load(page: Page, url: str) -> dict[str, float]:
    # about:blank first: Edge's metrics start again at 0 with each new document.
    page.call("Page.navigate", url="about:blank")

    def navigate() -> float:
        page.call("Page.navigate", url=url)
        return 0.0  # The new document's clock starts at its navigation.

    return _timed(page, navigate)


def _click(page: Page, text: str) -> dict[str, float]:
    return _timed(page, lambda: _evaluate(page, CLICK % {"text": json.dumps(text)}))


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("page", choices=PAGES)
    parser.add_argument("targets", nargs="+", metavar="PORT[:TEXT]")
    parser.add_argument(
        "--click",
        action="append",
        default=[],
        metavar="TEXT",
        help="Time a click on the element whose text is TEXT. Repeatable, in order.",
    )
    parser.add_argument("--runs", type=int, default=7, help="Rounds counted.")
    args = parser.parse_args()

    steps = args.click or [LOAD]
    timings: dict[tuple[str, str], list[dict[str, float]]] = defaultdict(list)
    with headless_browser(), Page(1400, 1000, verbose=False) as page:
        page.call("Performance.enable")
        page.call("Page.addScriptToEvaluateOnNewDocument", source=LONG_TASKS)
        for round_number in range(args.runs + 1):
            for target in args.targets:
                port, _, setup = target.partition(":")
                load = _load(page, f"http://localhost:{port}/{PAGES[args.page]}")
                if setup:
                    _click(page, setup)
                for step in steps:
                    timing = load if step == LOAD else _click(page, step)
                    # The first round warms Edge up.
                    if round_number > 0:
                        timings[(target, step)].append(timing)

    print(f"Medians of {args.runs} rounds, in ms")
    for (target, step), runs in timings.items():
        api, work, longest = (
            statistics.median(run[key] for run in runs)
            for key in ("api", "work", "longest")
        )
        print(
            f"{target:<20} {step:<12} api {api:4.0f}  work {work:4.0f}"
            f"  longest {longest:4.0f}"
        )


if __name__ == "__main__":
    main()
