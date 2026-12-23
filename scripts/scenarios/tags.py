"""
Click through the tag features in headless Edge, and check the rows each click writes
and the totals the Dashboard then shows. Exits with 1 if a check fails.

Works on a copy of the DB, migrated by this checkout's code
(time_endpoints.migrated_copy()), and served by this checkout's server in this process:
the source DB is only read. The server serves frontend/dist: after a frontend change,
`npm run build` first.

The data needs an app tagged in the default group, and a second tag in that group. The
script picks them from the data. It ends by deleting what it created, through the UI,
and checks the rows are back as they were.

It doesn't check what a click reaches, nor the page's errors and warnings:
frontend/scripts/inspect.mjs does, on any instance, without writing.

Run from the project root:
    python -m scripts.scenarios.tags                    # a copy of the dev DB
    python -m scripts.scenarios.tags --data-dir %LOCALAPPDATA%\\GameTracker
"""

import argparse
import json
import os
import threading
import time
import urllib.request
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager

from backend.server import create_server
from database.config import DATA_DIR_ENV_VAR, database_path
from scripts.action_diff import get_table_changes, print_table_changes, read_tables
from scripts.migration_diff import print_changes
from scripts.headless_browser import Page, launched_browser
from scripts.time_endpoints import migrated_copy

PORT = 8790
BASE = f"http://localhost:{PORT}"
MAX_ROWS = 6  # Rows printed per table and kind
FIND_TIMEOUT_S = 4
# A key's name, its Windows key code, and the character it types: without "\r", Edge
# sends no keypress, and an Enter in a field commits nothing.
ENTER = ("Enter", 13, "\r")
ESCAPE = ("Escape", 27, "")
# The names the script creates. The tagged app's tag name is created in the new group
# too: a name is unique inside its group only.
GROUP, RENAMED_GROUP = "Clicks group", "Clicks renamed"
TAG_A, TAG_B, RENAMED_TAG = "clicks-a", "clicks-b", "clicks-renamed"
# The legend: the tags with at least NAMED_MIN_SHARE of the total, then "Other" and the
# tags it sums (frontend/src/charts/slices.ts), with the apps of no tag as "No tag"
# (composables/useFilters.ts). Its rows go on pages (DistributionPie.vue).
NAMED_MIN_SHARE = 0.01
OTHER_LABEL, NO_TAG_LABEL = "Other", "No tag"
# The Dashboard's titles, and its app filter's button.
TITLE = """[...document.querySelectorAll('h2')]
  .map((h) => h.textContent.trim())
  .find((t) => t.startsWith('Time per'))"""
APP_FILTER = """document.querySelector('.app-picker__label')
  .textContent.replace(/\\s+/g, ' ').trim()"""
NEXT_PAGE = 'button[aria-label="Next page"]'
HAS_NEXT_PAGE = f"document.querySelector('{NEXT_PAGE}')?.disabled === false"
LEGEND = """[...document.querySelectorAll('.distribution__item')].map((item) => [
  item.querySelector('.distribution__name').textContent.trim(),
  item.querySelector('.distribution__value').textContent.trim(),
])"""
ERROR_SHOWN = (
    "[...document.querySelectorAll('.error')].some((e) => e.textContent.trim())"
)
# Returns the centre of the first visible element matching the selector whose text is
# the text (any text if null), scrolled into view if needed, or null.
CENTRE = """(() => {
  const found = [...document.querySelectorAll(%(selector)s)].find((e) =>
    e.getClientRects().length
    && (%(text)s === null || e.textContent.replace(/\\s+/g, ' ').trim() === %(text)s))
  if (!found) return null
  let r = found.getBoundingClientRect()
  // Only when out of view: any scroll closes an open dropdown (useDropdown.ts).
  if (r.top < 0 || r.bottom > innerHeight) {
    found.scrollIntoView({ block: 'center' })
    r = found.getBoundingClientRect()
  }
  return [r.x + r.width / 2, r.y + r.height / 2]
})()"""


class ClickPage(Page):
    """A Page that keeps its last /api/summary request's URL: the shown period's."""

    summary_url = ""

    def on_event(self, message: dict) -> None:
        if message.get("method") == "Network.requestWillBeSent":
            url = message["params"]["request"]["url"]
            if "/api/summary" in url:
                self.summary_url = url
        super().on_event(message)

    def click_on(self, selector: str, text: str | None = None) -> None:
        """
        Click the element that CENTRE finds, once it shows and stays in place: a
        dropdown can move as it opens. Doesn't wait for what the click loads: the step
        does, once.
        """
        expression = CENTRE % {
            "selector": json.dumps(selector),
            "text": json.dumps(text),
        }
        deadline = time.monotonic() + FIND_TIMEOUT_S
        previous = None
        while True:
            point = self.evaluate(expression)
            if point and point == previous:
                break
            if time.monotonic() > deadline:
                raise SystemExit(f"Not found, or moving: {selector} {text or ''}")
            previous = point
            time.sleep(0.1)
        self.click(*point, settle=False)

    def press(self, key: tuple[str, int, str]) -> None:
        """Press and release ENTER or ESCAPE."""
        name, key_code, text = key
        for event, typed in (("keyDown", text), ("keyUp", "")):
            self.call(
                "Input.dispatchKeyEvent",
                type=event,
                key=name,
                code=name,
                windowsVirtualKeyCode=key_code,
                text=typed,
            )

    def type_in(self, selector: str, value: str) -> None:
        """Click the field, replace its text, press Enter, wait for the write."""
        self.click_on(selector)
        self.evaluate("document.activeElement.select()")
        self.call("Input.insertText", text=value)
        self.press(ENTER)
        self.settle()

    def pick(self, button: str, option: str) -> None:
        """Open a dropdown and click its option whose text is `option`."""
        # A dropdown stays open after a pick: a click on its button would close it.
        self.press(ESCAPE)
        self.click_on(button)
        self.click_on(".dropdown:popover-open .dropdown__option", option)


class Checks:
    """The steps' checks, on the copy's rows and on the page."""

    def __init__(self, page: ClickPage):
        self.page = page
        self.start = self.tables = read_tables(database_path())
        self.failures: list[str] = []

    def step(
        self,
        title: str,
        action: Callable[[], object],
        changes: dict[str, tuple[int, int, int]] | None = None,
        shown: Callable[[], tuple[object, object]] | None = None,
    ) -> None:
        """
        Run the action and print the rows it changed. Check them against `changes`:
        per table, the rows added, removed and changed; the other tables unchanged. Then
        `shown` returns what the page shows and what it should show.
        """
        print(f"\n== {title}")
        action()
        self.page.settle()
        after = read_tables(database_path())
        counts = {}
        for table, (columns, rows) in self.tables[0].items():
            print_table_changes(table, columns, rows, after[0][table][1], MAX_ROWS)
            if any(kind := get_table_changes(rows, after[0][table][1])):
                counts[table] = tuple(len(rowids) for rowids in kind)
        print_changes(self.tables[1], after[1], missing=0)
        self.__expect(title, "rows", counts, changes or {})
        self.__expect(title, "rows pointing to no row", after[1], self.tables[1])
        self.tables = after
        if shown:
            self.__expect(title, "page", *shown())

    def end(self) -> None:
        """
        Print the rows changed since the start, and check each table holds the start's
        rows again: by their values, as a row deleted and added back has a new rowid.
        """
        print("\n== From the start to the end")
        changed_tables = []
        for table, (columns, rows) in self.start[0].items():
            end_rows = self.tables[0][table][1]
            print_table_changes(table, columns, rows, end_rows, MAX_ROWS)
            if sorted(rows.values(), key=repr) != sorted(end_rows.values(), key=repr):
                changed_tables.append(table)
        self.__expect("the end", "tables with other rows", changed_tables, [])

    def __expect(self, title: str, what: str, actual, expected) -> None:
        if actual == expected:
            print(f"  ok, {what}")
        else:
            print(f"  FAILED, {what}: {actual}\n  expected: {expected}")
            self.failures.append(f"{title}: {what}")


def _api(path: str):
    with urllib.request.urlopen(f"{BASE}/api{path}") as response:
        return json.load(response)


def _format_short(seconds: float) -> str:
    """formatShort (frontend/src/utils/format.ts): "2h 14m", "14m", "14s"."""
    total = max(0, int(seconds))
    hours, minutes = total // 3600, total % 3600 // 60
    if hours:
        return f"{hours}h {minutes:02}m"
    return f"{minutes}m" if minutes else f"{total}s"


def _expected_legend(page: ClickPage, group_name: str) -> list[list[str]]:
    """The legend per tag of the group, from the totals of the period the page shows."""
    with urllib.request.urlopen(page.summary_url) as response:
        totals = json.load(response)
    group = next(g for g in _api("/tag-groups") if g["name"] == group_name)
    seconds = Counter()
    for total in totals:
        tag = next(
            (t["name"] for t in group["tags"] if total["app_id"] in t["app_ids"]),
            NO_TAG_LABEL,
        )
        seconds[tag] += total["duration"]
    ranked = seconds.most_common()
    total = sum(seconds.values())
    named = [(name, s) for name, s in ranked if s >= NAMED_MIN_SHARE * total]
    legend = [[name, _format_short(s)] for name, s in named]
    if rest := ranked[len(named) :]:
        legend.append([OTHER_LABEL, _format_short(sum(s for _, s in rest))])
        legend += [[name, _format_short(s)] for name, s in rest]
    return legend


def _legend(page: ClickPage) -> list[list[str]]:
    """
    The rows of the Dashboard's legend, page after page, without the "Other" row that a
    page repeats on top.
    """
    rows = page.evaluate(LEGEND)
    while page.evaluate(HAS_NEXT_PAGE):
        page.click_on(NEXT_PAGE)
        rows += [row for row in page.evaluate(LEGEND) if row not in rows]
    return rows


@contextmanager
def _served() -> Iterator[None]:
    """This checkout's server on PORT, in a thread of this process."""
    server = create_server(PORT)
    thread = threading.Thread(target=server.run)
    thread.start()
    try:
        while not server.started:
            # uvicorn ends its thread when it can't bind the port.
            if not thread.is_alive():
                raise SystemExit(f"The server didn't start on port {PORT}")
            time.sleep(0.05)
        yield
    finally:
        server.should_exit = True
        thread.join()


def _click_through(page: ClickPage, checks: Checks) -> None:
    default_group = next(g for g in _api("/tag-groups") if g["is_default"])
    names = {a["app_id"]: a["name"] for a in _api("/apps")["all"]}
    name_counts = Counter(names.values())
    # The page's elements are found by the app's name, which two apps can share.
    tagged, app = next(
        (
            (tag, names[app_id])
            for tag in default_group["tags"]
            for app_id in tag["app_ids"]
            if name_counts[names[app_id]] == 1
        ),
        (None, None),
    )
    other = next((t for t in default_group["tags"] if t is not tagged), None)
    if not (tagged and other):
        raise SystemExit(
            "No app of a unique name tagged in the default group,"
            " or no second tag in it"
        )
    group = default_group["name"]
    step = checks.step

    page.open(f"{BASE}/#/tags")
    step(
        f"Tags: create the group {GROUP!r}",
        lambda: page.type_in('input[aria-label="New group"]', GROUP),
        {"tag_group": (1, 0, 0)},
    )
    step(
        f"Tags: create the tags {TAG_A!r} and {TAG_B!r} in it",
        lambda: [
            page.type_in(f'input[aria-label="New tag in {GROUP}"]', name)
            for name in (TAG_A, TAG_B)
        ],
        {"tag": (2, 0, 0)},
    )
    step(
        f"Tags: rename {TAG_A!r} to {RENAMED_TAG!r}, Enter leaves the field",
        lambda: page.type_in(
            f'input[aria-label="Name of the tag {TAG_A}"]', RENAMED_TAG
        ),
        {"tag": (0, 0, 1)},
        lambda: (page.evaluate("document.activeElement.tagName"), "BODY"),
    )
    step(
        f"Tags: rename the group to {RENAMED_GROUP!r}",
        lambda: page.type_in(
            f'input[aria-label="Name of the group {GROUP}"]', RENAMED_GROUP
        ),
        {"tag_group": (0, 0, 1)},
    )
    step(
        f"Tags: a second {TAG_B.upper()!r} in the group is refused (case ignored)",
        lambda: page.type_in(
            f'input[aria-label="New tag in {RENAMED_GROUP}"]', TAG_B.upper()
        ),
        shown=lambda: (page.evaluate(ERROR_SHOWN), True),
    )
    step(
        f"Tags: {tagged['name']!r} in the new group is allowed, as in another group",
        lambda: page.type_in(
            f'input[aria-label="New tag in {RENAMED_GROUP}"]', tagged["name"]
        ),
        {"tag": (1, 0, 0)},
    )
    step(
        f"Tags: colour {RENAMED_TAG!r} green",
        lambda: (
            page.click_on(f'button[aria-label="Colour of the tag {RENAMED_TAG}"]'),
            page.click_on('.dropdown:popover-open button[aria-label="green"]'),
        ),
        {"tag": (0, 0, 1)},
    )
    step(
        f"Tags: tick {app} in the apps of {RENAMED_TAG!r}",
        lambda: page.pick(f'button[aria-label="Apps tagged {RENAMED_TAG}"]', app),
        {"app_tag": (1, 0, 0)},
    )
    step(
        f"Tags: the default group {group!r} has no delete button",
        lambda: None,
        shown=lambda: (
            page.evaluate(
                f"!!document.querySelector('[aria-label=\"Delete the group {group}\"]')"
            ),
            False,
        ),
    )

    page.open(f"{BASE}/#/apps")
    step(
        f"Apps: {app}'s {RENAMED_GROUP!r} from {RENAMED_TAG!r} to {TAG_B!r}, in place",
        lambda: page.pick(f'button[aria-label="{RENAMED_GROUP} of {app}"]', TAG_B),
        {"app_tag": (0, 0, 1)},
    )
    step(
        f"Apps: {app}'s {group!r} from {tagged['name']!r} to {other['name']!r}",
        lambda: page.pick(f'button[aria-label="{group} of {app}"]', other["name"]),
        {"app_tag": (0, 0, 1)},
    )
    step(
        f"Apps: {app}'s {group!r} to None",
        lambda: page.pick(f'button[aria-label="{group} of {app}"]', "None"),
        {"app_tag": (0, 1, 0)},
    )
    step(
        f"Apps: {app}'s {group!r} back to {tagged['name']!r}",
        lambda: page.pick(f'button[aria-label="{group} of {app}"]', tagged["name"]),
        {"app_tag": (1, 0, 0)},
    )

    page.open(f"{BASE}/#/dashboard")
    step(
        "Dashboard: 12 months",
        lambda: page.click_on('[aria-label="Time period"] button', "12 months"),
    )
    step(
        f"Dashboard: per {group}, the legend sums the apps per tag",
        lambda: page.pick('button[popovertarget="breakdown"]', f"Per {group}"),
        shown=lambda: (
            (page.evaluate(TITLE), _legend(page)),
            (f"Time per {group}", _expected_legend(page, group)),
        ),
    )
    step(
        f"Dashboard: per {RENAMED_GROUP}",
        lambda: page.pick('button[popovertarget="breakdown"]', f"Per {RENAMED_GROUP}"),
        shown=lambda: (_legend(page), _expected_legend(page, RENAMED_GROUP)),
    )
    step(
        f"Dashboard: the app filter's tag {tagged['name']!r} ({group})",
        lambda: (
            page.press(ESCAPE),
            page.click_on('button[popovertarget="app-picker"]'),
            page.click_on('button[popovertarget="app-picker-groups"]'),
            page.click_on("#app-picker-groups .dropdown__option", group),
            # Closes the group dropdown only: it covers the tags.
            page.press(ESCAPE),
            page.click_on(".app-picker__tag .chip", tagged["name"]),
        ),
        shown=lambda: (page.evaluate(APP_FILTER), tagged["name"]),
    )
    step(
        "Dashboard: × shows all apps again",
        lambda: (
            page.press(ESCAPE),
            page.click_on('button[aria-label="All apps"]'),
        ),
        shown=lambda: (page.evaluate(APP_FILTER), "All apps"),
    )
    step(
        "Dashboard: × shows no grouping again",
        lambda: page.click_on('button[aria-label="No grouping"]'),
        shown=lambda: (page.evaluate(TITLE), "Time per app"),
    )

    # Deleted through the UI, as a person would. Without this, confirm() would block.
    page.open(f"{BASE}/#/tags")
    page.evaluate("window.confirm = () => true")
    step(
        f"Tags: delete the tag {RENAMED_TAG!r}",
        lambda: page.click_on(f'button[aria-label="Delete the tag {RENAMED_TAG}"]'),
        {"tag": (0, 1, 0)},
    )
    step(
        f"Tags: delete the group {RENAMED_GROUP!r}, its tags and their apps' rows",
        lambda: page.click_on(f'button[aria-label="Delete the group {RENAMED_GROUP}"]'),
        {"tag_group": (0, 1, 0), "tag": (0, 2, 0), "app_tag": (0, 1, 0)},
    )
    checks.end()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--data-dir", help="default: the dev data folder")
    args = parser.parse_args()
    if args.data_dir:
        os.environ[DATA_DIR_ENV_VAR] = args.data_dir
    source = database_path()
    # sqlite3.connect() would create an empty DB.
    if not os.path.exists(source):
        parser.error(f"no DB at {source}")
    print(source)

    with migrated_copy(source), _served(), launched_browser() as devtools_port:
        with ClickPage(devtools_port, 1400, 1000, verbose=False) as page:
            checks = Checks(page)
            _click_through(page, checks)
    if checks.failures:
        raise SystemExit("\nFailed:\n" + "\n".join(checks.failures))
    print("\nEvery check passed")


if __name__ == "__main__":
    main()
