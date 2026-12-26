# game_tracker — context for Claude

## What this is
A **lightweight** Windows utility that tracks how long each app (games first) is open,
in the foreground and idle, and reports it on a local dashboard. A poller and a server
run all day from startup tasks, so their cost (CPU, RAM, disk writes, startup time)
matters more than features. It is a single-user, local-only tool, but it has a few
users: a new install step has to be told to them.

The maintainer writes the Python (poller, FastAPI, hand-written SQL) and is new to JS
tooling. They maintain the code themselves: code they don't understand is a liability.
Explain the mechanism behind a non-obvious choice, demonstrate rather than assert, and
say when something comes from memory rather than from a source you checked.

## Maintaining this file
This file holds the conventions that are written nowhere else. Whenever a review
settles a convention (a naming, a "we always do X this way", a rejected pattern, a
gotcha), **suggest adding or updating the note here** at that moment, in the same
short style. Same for a script or a check that isn't in "Verifying changes": suggest
committing and documenting it (see there).

## Stack
- `poller/`: reads Windows every second (pywin32, psutil), keeps the open sessions in
  memory, upserts them to SQLite. Optional tray icon (`--tray`).
- `database/`: the DB location, migrations, snapshots and backups. SQLite in WAL mode.
- `backend/`: FastAPI, SQL over the same DB (its only writes: an app's name and tags,
  and the tags themselves),
  server-sent events. Serves the built frontend.
- `frontend/`: Vue 3.5 + Vite + TypeScript + Chart.js (vue-chartjs).
- No ORM, on purpose: hand-written SQL and migrations.
- Architecture diagram and data folders: `README.md`. Decisions and measurements:
  `docs/*.md`. Ideas and investigation notes: `todo.md`.

## Everywhere: fast, consistent, small
- **Fast and reactive.** Visible lag in a feature is a bug, and a tenth of a second
  already feels slow: aim well under it. Any change that can affect speed (a query, an
  endpoint, a chart's rendering, an import, a poll's work) is measured before and
  after (`209 ms → 7 ms`), on realistic data (a simulated year, not only the dev DB),
  and the numbers go in the reply and the commit.
- **If it has been done once, do it the same way again.** Before writing a helper, a
  SQL fragment, a component, a CSS class or a name, look for the existing one and
  reuse or extend it. Two ways to do the same thing is a review comment.
- **Less code wins.** A change that adds much more code than it removes for the same
  behaviour gets reverted, even if it is "cleaner".
- **No code for one special case or for legacy rows.** Code is for the everyday rows.
  Old data that doesn't fit is fixed once, by hand (a one-off SQL run, not committed,
  after `python -m database.snapshot`), and new rows never carry compatibility
  properties. A 5-line fix for one case is a smell: look for the general cause.
- **No patches over a wrong model.** Don't cap, clamp or special-case a value to hide a
  bug; find the definition that has no inconsistency.
- **Use the tool the standard way.** If a solution bends a framework (signal wrappers,
  hand-rolled machinery), prefer the plain approach, even with a small loss.
- **Generated files are temporary by default.** A script writes to a temp folder,
  with fixed file names (each run replaces the last) or deleted at exit
  (`tempfile.TemporaryDirectory`, `mkdtemp` + `rmSync`), never to the repo or the
  maintainer's folders unless asked.
- **A script never destroys data it didn't make.** It opens a DB it reads read-only
  (`mode=ro`) and works on a copy. It writes a DB only in an empty folder or its own
  default one; replacing a real DB backs it up first (`snapshot --to-dev`). It deletes
  files by name, never a folder, except a temporary one it made: a data folder holds
  its backups.
- **Fail loudly** rather than fall back silently, unless the fallback is the intended
  behaviour and documented.
- **Temporary code says so**: its docstring says it is temporary and names the
  `todo.md` item that removes it.
- Front and back names may differ: the backend is technically right, the frontend
  speaks to users.

## Vocabulary
One word per concept, in code, comments, docs and commit messages.
- **foreground** (not "front", "focus", "active window"): the window Windows has in
  front. **active** and **idle** split foreground time: idle = no input for
  `IDLE_THRESHOLD_SECONDS`. **open**: the app has a session. **background**: open, not
  in the foreground, not stored.
- "idle" in code; "AFK" only in text the frontend shows. The dashboard badge says
  "focused".
- **session** (`game_session`): one app, open to closed. **foreground interval**
  (`game_session_foreground_interval`): same concept, finer granularity.
- **bucket** for a time slice (never "block"). **Timeline** for the per-day view
  (never "gantt").
- **app**: identified by `app_id`, not by name.

## Poller
- **Isolation of concepts.** One module per concern: `win_api.py` reads Windows,
  `app_resolver.py` turns windows into apps and an exe into a name, an icon and
  default tags, `session_handler.py` holds the sessions, `notify.py` talks to the
  server, `tray.py` draws the icon, `tracking.py` says whether it tracks. A class doesn't reach into
  another's concern: the registry doesn't call the notifier, it keeps its last state
  and returns whether it changed. The poller and the server share only the DB, the
  notify POST and the tracking event (`tracking.py`). The event says what is true now
  (running, tracking or paused); the DB keeps what happened, written when it changes.
- **One entry point per state change.** When something can leave a state in several
  ways (close, interrupt, pause), one private helper does every step and every path
  calls it. Remove public methods that do only part of the job.
- **The transaction belongs to the connection's owner** (`GameSessionRegistry`), not to
  per-row writes.
- **Group state that changes together** in a small dataclass (`OpenForegroundInterval`)
  so it reads which values come from where.
- **Clocks**: durations add up `time.monotonic()` intervals; timestamps come from the OS
  clock and are stored as naive local time to the millisecond
  (`datetime_to_naive_sqlite_ms`).
- **Name every magic number**, at the top of the module or in the function. Flags are
  named constants combined with `|`, not a hex literal.
- **Win32 calls**: above each one, say what it returns, with an example value. Prefer a
  short summary at the top of a function (steps, API used) over details spread in it.
- Private helpers start with `_` (module) or `__` (class), so the entry point is
  obvious.
- Reuse `database/logging_setup.py`; don't configure logging again.
- **Cost**: a new import, thread or loop gets measured (`python -X importtime`, a timed
  run) and the numbers go in the reply or the doc. Optional features import their
  dependencies only behind their flag, as `--tray` does.

## Database
- Migrations live in `database/migrations.py`: append only, each one checked by its
  sha256, so a migration that has run never changes. One concern per migration (a
  table rebuild and its backfill are two). A temp table is fine in a migration.
- **Tell the maintainer about every migration** (they review it; it runs by itself at the
  next start) and every changed install step, which they pass on to users. Run it on the
  dev DB before merging; an update backs prod up first.
- Names say the concept: `exe_name`, not `key`. Booleans `is_*` (stored 0/1, `CHECK`
  constrained); durations `*_duration_seconds`; timestamps `*_at`, naive local text.
- **A choice from a fixed list** (a tag's colour) is checked by the route that writes it
  (a pydantic `Literal`, 422), not by a `CHECK`: in SQLite, changing a `CHECK` is a table
  rebuild.
- Columns read from the exe share the `exe_` prefix: `exe_name` (the identity,
  lowercased: `discord.exe`), `exe_stem` (`Discord`), `exe_path`,
  `exe_version_info_name` (from its version resource).
- An index comes with a measurement (`scripts/time_endpoints.py --compare origin/main`,
  on a simulated year built on main) written in the migration's comment, with the date.
- **A migration changes only what it says.** Run `scripts/migration_diff.py` on a prod
  copy: it prints the lines of the stored CREATE statements each migration removes and
  adds, the tables whose row count changes, and the rows left pointing to no row. A
  table rebuild shows only its intended change; its output goes in the reply.
- **`foreign_keys` is off**, so nothing cascades: a route that deletes rows also
  deletes the rows pointing to them, in one transaction (`delete_tag_group`). A
  migration that adds a reference updates those routes; `scripts/action_diff.py`
  shows the rows left pointing to no row by a click.
- **A backfill checks each way its rows are made**: which code writes them, and which
  columns it fills. Each source covers only some of them (migration 17: apps with no
  session, apps with no path;
  `docs/postmortems/2026-12-20-migration-18-failed-for-a-user.md`).

## API (`backend/api/`)
- **One module per concern**, its routes and the functions only they use: `ongoing`,
  `apps`, `totals` (`/summary`), `timeseries`, `timeline`. A fragment or a parser
  used by several modules goes in `helpers.py`; `__init__.py` gathers the routers.
- **Logic in SQL.** Python parses the request, runs the query, shapes the response;
  the computation (filtering, bucketing, ranking, grouping) is SQL. If Python is
  reshaping rows, try a SQL version first.
- **Named CTEs with a clear intent**, in the order the computation reads: bounds, then
  totals, then ranking, then reconstruction. A CTE's name says what each of its rows is
  (`ranked_app_per_bucket`, `top_app_per_bucket`, `top_app_span_per_bucket`), and a
  one-line comment above it says what it holds. Prefer a named CTE to a subquery: a
  subquery has no name, so its intent is lost.
- **Window functions over self-joins** when they read better (`lag()`, `lead()`,
  `row_number()`).
- **Qualify every column in a statement that reads several tables**, even when
  unambiguous. Don't in a single-table `from`.
- **Shared SQL fragments are functions**, never module constants:
  `get_*_clause()` returns `(sql, params)`, `get_*_column()` a column, `get_*_join()` a
  join, and `*_statement()` a full statement (the suffix says it returns text, not
  rows). Compose with f-strings everywhere, named `:parameters`, and `merge_params()`
  when fragments bring their own.
- **Function names say the transformation**: `get_timeline_grouped_foreground_intervals`,
  not `get_timeline_foreground_intervals`. A long endpoint is split into one function
  per query; they take the request's single connection as an argument.
- Rows go out through `dictify_rows(rows, bool_columns=..., json_columns=...)`: booleans
  as true/false, a `json_group_array()` column as the array it holds.
- A route's 404: `row_or_404(row, detail)` when it needs the row,
  `check_existence(connection, table, id)` when it only needs to know the row exists
  (`helpers.py`).
- A list parameter: `executemany()` to insert one row per item. To filter on it, one JSON
  array read with `in (select value from json_each(:ids))`: `sqlite3` can't bind a list,
  and the SQL stays the same whatever its length.
- **The response has the shape the view needs**: e.g. `/timeseries` lists every bucket,
  empty ones too, so it is the chart's x-axis as is. Reuse field names across endpoints
  (`activity_duration_seconds`, `idle_duration_seconds`, `duration`, `app_id`, `name`).
- Constants at the top of the file (`ICON_CACHE_SECONDS`), not inline numbers.
- **Measure before switching** a query's shape (CTE vs subquery, join vs scalar read);
  keep the numbers and the date in a comment when they justify the choice.

## Frontend (`frontend/src/`)
- **Reusable, yet simple.** Reuse before writing: `usePolling`, `useFilters`, `useWrite`,
  `usePalette`, `useColorMode`, `PanelState`, `AppIcon`, `DistributionPie`,
  `rankEntries`, `tooltipTheme` (`charts/theme.ts`), `pad2` (`utils/format.ts`),
  `toDayString`/`fromDayString` (`utils/datetime.ts`), `readStorage`/`writeStorage`
  (`utils/storage.ts`), `toError` (`utils/error.ts`), and the shared classes in `styles/base.css` (`.stack`,
  `.filters`, `.segmented`). A value computed twice becomes a helper.
- **But no generic machinery for one user.** A component gets the specific prop it
  needs (`AppStatTile` takes an `app_id`) rather than a slot "in case". Drop a `watch()`
  or an abstraction that nothing needs yet.
- **The backend shapes the data, the frontend displays it**: colours, formatting,
  axis ranges, labels. Heavy reshaping in a component means the endpoint should change.
- Read props through getters (`() => props.day`), as elsewhere, not `toRef`.
- **Colours**: every UI colour is a token in `styles/tokens.css`; app colours come from
  the selected palette, tag colours from their own tokens, never from the palette. A legend or accent tied to the apps uses the palette's first
  colour, not a grey.
- **Styles**: shared rules in `base.css`, a component's own rules scoped in it. No
  inline styles for static values, no `:deep` without a reason.
- **Breakpoint**: narrow is `@media (width <= 720px)`, its complement `(width > 720px)`.
  Range syntax only; the literal is repeated, as CSS can't name it yet (no
  `@custom-media` in Chromium).
- **A highlight that several things can trigger** (a chart and its legend) is one
  state class (`distribution__item--hovered`), not `:hover` plus a class.
- **Columns that line up** (the Apps page): one grid on the list, each row and header a
  `subgrid` of it. What changes per row (a renamed app's ×) stays inside
  its column's cell.
- **UI text is minimal**, British spelling ("colour"; identifiers stay `color`). No hint
  or bracketed explanation the user doesn't need: people experiment.
- **No new dependency** without asking. Use `npx --no-install`, or `npm run` from
  `frontend/`: a bare `npx` downloads what it doesn't find.

## Comments, docstrings, docs
- **Simple words, simple sentences.** If a sentence needs rereading, rewrite it. Name
  the thing ("the stream", "the poller's last poll") rather than "it".
- **The noun, then what happens to it**: "the group shown in the list", "the apps kept
  by the filter", not "the group whose tags the list shows" or "the apps the filter
  keeps". A clause whose subject comes between the noun and its verb is read twice.
- **Say what the code does now**, not its history or what was removed.
- **Don't comment code that reads well**, nor standard CSS or language features.
- **One place per fact.** A docstring says what the function does and points to
  `docs/*.md` for the mechanism; a template comment doesn't repeat the script's. Before
  writing a comment, check the fact isn't already written nearby.
- Conditions are explained by a one-line comment above each `if`, not by bullets in the
  docstring.
- **Don't rewrite a docstring the maintainer has hand-edited** unless asked.
- Decisions, measurements and screenshots go in `docs/*.md`, with dates. A `todo.md`
  item is 1–2 lines unless it carries investigation notes.
- A postmortem is one file in `docs/postmortems/`, named after its date and title
  (`2026-12-20-migration-18-failed-for-a-user.md`).

## Working together
- **One concern per MR**, stacked when they depend on each other. Never backend and
  frontend in the same MR. Cleanups, renames and refactors get their own MR.
- **No MR descriptions, no commit bodies**: open PRs with an empty body. A commit
  message is its subject line only, `type(scope) : subject` (`feat`, `fix`,
  `refactor`, `docs`; scopes `poller`, `backend`, `frontend`, `db`, `scripts`). The why
  goes in the review, not the commit.
- Don't commit, push or merge unless asked; the maintainer reviews and squash-merges.
  "Don't touch anything" means answer only.
- After a squash merge GitHub rebases the next stacked branches itself: fetch before a
  force-push, and lease on the freshly fetched SHA
  (`--force-with-lease=branch:<sha>`).
- A commit that only rewords or reformats goes in `.git-blame-ignore-revs` once it
  is merged: its SHA on main, as the squash merge makes a new one.
- **When asked a question, answer it** (with your opinion and the trade-off) before
  changing code. Challenge a choice when you disagree.
- **Ask before installing or downloading anything**, with its size. Don't disturb running
  processes: check what runs (process command lines) before saying so, and build failure
  cases in isolation, not by moving real files. Never touch the prod install
  (`%LOCALAPPDATA%\Programs\GameTracker`), and never run an installer on the
  maintainer's account: it updates prod.

## Formatting
`black`, default settings (88 columns), and `isort`, with black's profile
(`pyproject.toml`): both from `requirements-dev.txt`. Some committed files aren't
formatted yet, so format only what you touch.

## Verifying changes
**A script you write to investigate is worth committing**: querying the DB, logging the
foreground window, timing a query. Put it in `scripts/` and document it: in
`README.md` if the maintainer would run it, here if it's for you. There are no tests
yet, but unit and end-to-end tests are welcome.

**Scripts follow the code**: an MR updates every script its change affects, so each
one still runs and still covers what it is for. Which change touches which script:
- an endpoint the pages call (its path, its parameters): time_endpoints' `_calls()`;
- a table or a column, or how its rows are made: `simulate_year`, so the simulated
  year holds the rows prod would;
- a page, or a control on one: inspect.mjs's `STEPS`, and for a page `PAGES`
  (screenshot_diff, time_page); a control the README's images click:
  readme_screenshots' `SHOTS`, readme_demo's `_click_through()`;
- the UI of a feature a scenario covers: the scenario, run before the MR;
- a startup task: `installer/startup_tasks.ps1`; a step an install or an update needs:
  `installer/game_tracker.iss`;
- a file or a folder the app needs at runtime: `build_bundle.ps1`'s `$AppFiles`, the
  release's whitelist; a runtime package: `requirements.txt`, with its dependencies.

`action_diff` and `migration_diff` read every table, so a new one needs nothing.

Run from the repo root, Windows paths (`.venv\Scripts\python.exe`).

```powershell
# Dev instance, on the project folder's data (not prod's)
.venv\Scripts\python.exe -m poller                 # runs the migrations on the dev DB
.venv\Scripts\python.exe -m backend.server --dev   # :8000
cd frontend; npm run dev                           # :5173, proxies /api to :8000
# The server refuses to start without frontend/dist, even with --dev and Vite: in a
# fresh checkout or worktree, `npm run build` once first.
# After a rebase or a branch switch under a running Vite, restart it: its watcher can
# keep an intermediate version of a file. Same after several quick saves of one file (a
# script that saves it once per replacement): it once served a stale <script>.
# Stopping a background `npm run dev` can leave its node process listening: stop the
# process that owns the port. Same for the server: .venv's python.exe is a launcher that
# starts the real Python, and --dev starts a worker under it. Stop the whole tree:
# `taskkill /T /F /PID <launcher's pid>`.

# Frontend types (not part of the build)
cd frontend; npm run typecheck

# Optional, ~17 s, needs the backend: clicks through the pages in headless Edge
cd frontend; npm run inspect

# A scenario (scripts/scenarios/, one per feature) clicks through a feature in headless
# Edge, on a copy of a DB (default: the dev DB), and checks the rows each click writes
# and what the page shows. It runs its own server, on frontend/dist: `npm run build`
# after a frontend change. The tag features and the Dashboard's totals per tag, ~65 s:
.venv\Scripts\python.exe -m scripts.scenarios.tags

# Does a frontend change look the same? ~20 s. Run main's dev frontend and the branch's
# side by side (`npx --no-install vite --port 5175` in the branch's checkout), then this
# screenshots every page on both in headless Edge and counts the pixels that differ.
# In a worktree whose node_modules is a junction to the main one, serve a build instead
# (`npx --no-install vite build`, then `vite preview --port 5175`): two dev servers
# share node_modules/.vite, and the one started last breaks the other (a blank page).
# --hover PAGE:X,Y adds a screenshot with the mouse at X,Y, for tooltips.
# --click PAGE:X,Y clicks first, e.g. a period button (the period isn't in the URL).
.venv\Scripts\python.exe -m scripts.screenshot_diff 5173 5175

# The README's screenshots, on a copy of the installed DB served on its own port (the
# script's docstring: how). After a visible change to Live, the Dashboard or the
# Timeline; open the PNGs before committing them.
.venv\Scripts\python.exe -m scripts.readme_screenshots 8790 --out docs\images\readme

# The README's demo, a GIF of clicks from the Dashboard to Live, ~30 s, on a copy of the
# installed DB that it serves itself, with the apps of OPEN_APPS shown as open. Open it
# before committing it: it shows real apps.
.venv\Scripts\python.exe -m scripts.readme_demo

# Is a frontend change slower? A page's load, or clicks in it, on two or more running
# builds (not Vite's dev server): API time, main-thread work, longest task. About 2 s
# per load and per click, for each target and round (7, plus one left out). Rounds
# alternate the targets and leave the first out: Edge compiles the page's code during
# the first loads, which favours whichever target runs last.
.venv\Scripts\python.exe -m scripts.time_page dashboard 8011 8012 --click "12 months" --click Day

# What each pending migration changes in the schema and the row counts, on a copy (the
# DB is only read). Default: the dev DB. Pass prod's path to check before an update.
.venv\Scripts\python.exe -m scripts.migration_diff %LOCALAPPDATA%\GameTracker\database\game_tracker.db

# What an action (a click in the dev dashboard, a poller run) changes: the rows it adds,
# removes and changes, and the rows pointing to no row. Default: the dev DB, only read.
.venv\Scripts\python.exe -m scripts.action_diff

# A year of made-up sessions at prod's rate, the "simulated year" to measure on.
# Its data folder is %TEMP%\game-tracker-simulated-year: serve it with --data-dir.
# The server doesn't migrate: after a new migration, build the year again.
.venv\Scripts\python.exe -m scripts.simulate_year

# Each endpoint's time and response size on the simulated year: before and after a
# change (--compare), or for a new endpoint. How to read them and how long a run takes:
# the script's docstring. Estimate it first; a change that may be slow starts with
# --runs 1 --rounds 1.
.venv\Scripts\python.exe -m scripts.time_endpoints --compare origin/main

# The tag colours of tokens.css, in every theme: inside sRGB, and readable on a chip.
# Exits 1 when one fails or can't be read. Run it after changing a --tag-* token, a
# --surface-2, or a theme.
.venv\Scripts\python.exe -m scripts.tag_colors

# The release bundle (docs/install.md), ~15 s: the embeddable Python with the runtime
# requirements, the app's tracked files and its built frontend, in
# %TEMP%\game-tracker-build\GameTracker. Downloads Python (11 MB) at its first run.
# -Iscc also builds the installer from it, next to it: GameTrackerSetup-<version>.exe.
.\scripts\build_bundle.ps1
.\scripts\build_bundle.ps1 -Iscc "C:\Program Files\Inno Setup 7\ISCC.exe"

# A change to how the poller or the server starts (its arguments, the tray, the task):
# start the bundle as the task does, from the bundle's folder, on a temp data folder and
# an unused port, then read its log. Building a class on its own once missed a NameError
# in start_tray().
cd $env:TEMP\game-tracker-build\GameTracker
python\pythonw.exe -m poller --data-dir $env:TEMP\game-tracker-tray-test --tray --server-port 8799

# A change to installer/startup_tasks.ps1, ~13 s, on the bundle (build it first): runs a
# copy of it on dummy tasks (GameTrackerTest*), and checks that an update stops the old
# processes before it starts the new ones, that -Remove leaves none, and that the real
# tasks keep their processes. Never test that script on the real task names, nor with
# stand-in functions over them: the script's docstring says why.
.\scripts\test_startup_tasks.ps1

# Import cost of a module
.venv\Scripts\python.exe -X importtime -m poller --help

# Prod update, the maintainer's: the installer built above (-Iscc), run over the install.
# It backs up the DB and restarts both tasks; the poller migrates at its start.
& "$env:TEMP\game-tracker-build\GameTrackerSetup-<version>.exe"
```

`screenshot_diff.py` is for you, not for the maintainer: run it before saying a
frontend change "looks the same", and open the saved PNGs yourself (in
`%TEMP%\game-tracker-screenshots\5173-5175`, one folder per pair of ports; leave
`--out` to its default). Live data moves between the two screenshots (timers, today's
totals, the cat): differences there are expected.

After an update with a migration, check `<data folder>\logs\poller.log`, the newest
backup in `<data folder>\database\backups` and the `schema_migration` table of the prod
DB.

A script that drives a headless Edge closes it with `Browser.close` and loads its
pages in the tab Edge opens at start, as `inspect.mjs` and `headless_browser.py`'s
`launched_browser()` and `Page` do.
Otherwise each run leaves a "Game Tracker" entry in Alt+Tab until Explorer
restarts. It starts Edge without `__COMPAT_LAYER` in its environment: VS Code has
one, and the processes it starts inherit it. With it set, Edge starts itself again
and exits at once, so the script waits for a process that is already gone and
deletes the profile while Edge still holds it.
