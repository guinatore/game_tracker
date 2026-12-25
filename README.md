# Game Tracker
Check how much you've played your games per day - What Steam and Windows won't tell you natively

<img src="docs/images/readme/dashboard-today.png" width="49%" alt="The Dashboard: today, per app">
<img src="docs/images/readme/dashboard-7-days-per-category.png" width="49%" alt="The Dashboard: the last 7 days, per category">
<img src="docs/images/readme/timeline.png" width="49%" alt="The Timeline: the apps over a day">
<img src="docs/images/readme/live.png" width="49%" alt="Live: the apps open now">

Game Tracker records how long each app is open, in the foreground and idle, and shows it
on a dashboard in your browser. Your data is strictly local: the app goes online only when
you click "Check for updates".

## One-click install

1. Download `GameTrackerSetup-<version>.exe` from the
   [latest release](https://github.com/guinatore/game_tracker/releases/latest).
2. Run it: one click, no admin rights needed.
3. Game Tracker starts right away, and restarts every time you log in. Click its tray
   icon, in the notification area (maybe behind the ^ arrow), to open the dashboard;
   right-click it to pause the tracking.

Windows SmartScreen may show **"Windows protected your PC"**, since the installer isn't
signed yet. Click "More info", then "Run anyway" to bypass it. With Smart App Control on
(Windows 11), Windows blocks it without that choice.

To update, right-click the tray icon, then "Check for updates". Uninstall it from Windows
Settings (Apps, Installed apps). Your data will stay in `%LOCALAPPDATA%\GameTracker`.

## Code signing policy

Free code signing provided by [SignPath.io](https://about.signpath.io/), certificate by
[SignPath Foundation](https://signpath.org/).

- Authors: [guinatore](https://github.com/guinatore)
- Reviewers: [guinatore](https://github.com/guinatore), who reviews every pull request
  from outside the team before it is merged
- Approvers: [guinatore](https://github.com/guinatore), who approves every signing of a
  release

Privacy: this program will not transfer any information to other networked systems
unless specifically requested by the user or the person installing or operating it. It
contacts GitHub only when you click "Check for updates", to read the latest release and
download its installer.

## Vision of this project
Lightweight utilitary to track and report on app usage. 
- [x] Record app sessions in a local db 
- [x] Track activity per session
- [x] Track idle time per session
- [x] Resolve app name and icon
- [x] Monitor the ongoing session
- [x] Monitor the top apps
- [x] Dynamic dashboard filters
- [x] Automatically launches on startup
- [x] One-click install

## Developer setup

First install the python setup from the root (tested with *python 3.13*) : 
- Setup a venv `python -m venv .venv`
- Activate it `source .venv/bin/activate` (Mac/Linux) `.venv\Scripts\activate` (Windows)
- Setup packages `pip install -r requirements.txt`, or `pip install -r requirements-dev.txt`
  to work on the project (adds the dev tools)

Then build the frontend from the `frontend/` folder (requires Node 20+, `winget install OpenJS.NodeJS.LTS`) :
- `npm install && npm run build`


## Run the project & Access the dashboard

### Dev

- Run poller : `python -m poller`
- Run backend : `python -m backend.server --dev`
- If you want to work on the latest frontend version,
  - Build it : `cd frontend && npm run build`
  - Visit `localhost:8000`
- If you intend on making changes on the frontend,
  - Run the auto-reloading dev frontend : `cd frontend && npm run dev`
  - Visit `localhost:5173`

### Production
- Run `GameTrackerSetup-<version>.exe`, from the latest release or built below: it
  registers the poller & backend as startup tasks
- Click the tray icon to open the dashboard

### Release bundle and installer
- Build the bundle (Python, the packages, the app and its frontend) : `.\scripts\build_bundle.ps1`,
  in `%TEMP%\game-tracker-build\GameTracker`
- To build the installer too, install Inno Setup 7.1.1 (https://jrsoftware.org/isdl.php,
  "innosetup-7.1.1-x64.exe"), then
  `.\scripts\build_bundle.ps1 -Iscc "C:\Program Files\Inno Setup 7\ISCC.exe"`
- Releases are built by GitHub from a tag: see `docs/install.md`


## Database

SQLite: **nothing to install**, Python ships its own, which the poller and server use. To inspect the DB by hand, **optionally** get the "command-line tools" bundle from https://www.sqlite.org/download.html.

## Data folder

Everything written by a poller/backend instance lives in its data folder. 
At most one poller per data folder can run. The data folder is the project folder by default, the one given
by `--data-dir` or the `GAME_TRACKER_DATA_DIR` env variable (poller and server).

- DB: `<data folder>\database\game_tracker.db`, with `game_tracker.db-wal` and
  `game_tracker.db-shm` next to it (SQLite's WAL journal, see `docs/cost.md`). The `-wal`
  holds the latest commits. To copy the DB alone, use SQLite's backup API that handles these:
  `python -m database.snapshot` backs up the installed DB to
  `<data folder>\database\backups` (the 10 newest are kept; `--data-dir .` for the dev
  DB), and `--to-dev` replaces the dev DB with a copy of it. Run it from the project root.
- Backups: `<data folder>\database\backups`. One per update, the 10 newest kept, and
  `last_start.db` and `previous_start.db`, the DB at the last two poller starts, before
  their migrations. A copy that fails SQLite's `quick_check` is deleted, so a corrupted
  DB never replaces a healthy backup (`database/snapshot.py`).
- Logs: `<data folder>\logs\poller.log` and `server.log` (prod server only, the dev server
  logs to its terminal), info level and above. The per-poll debug output only shows
  in a terminal. The poller logs
  its version (`VERSION`) at each start, and the commit when it runs from a git checkout.

- A dev server on realistic data: the simulated year
  (`python -m backend.server --dev --data-dir %TEMP%\game-tracker-simulated-year`, see
  `scripts/simulate_year.py`), or a copy of the installed DB (`--to-dev` above). Not on
  the installed data folder: the server writes to it (an app's name, tags).

## The poller and backend are startup tasks

The installer (`docs/install.md`) registers two Task Scheduler tasks that run with no
console window, at every logon:

- `GameTrackerPoller`: the poller.
- `GameTrackerServer`: the prod server. The dashboard is at `localhost:<port>`, reachable
  from this machine only: the first free port from 8765, chosen at the first install.

They run the installed code, in `%LOCALAPPDATA%\Programs\GameTracker`, with its own
Python: checking out a branch never changes what they run. An update is the installer
run over the install: it backs up the DB (`database.snapshot`), stops both tasks,
replaces the code and restarts them. To run main before a release, build the installer
(above) and run it.

Each task is re-triggered every 5 minutes, which relaunches its process if it crashed.
No admin rights needed. Uninstalling Game Tracker (Windows' installed apps) removes both
tasks and the code.

This is the real instance: its data folder is `%LOCALAPPDATA%\GameTracker`, so a dev
poller and dev server run from a terminal use the project folder at the same time.

## The poller has a tray icon

The poller task passes `--tray`, which shows a dot in the notification area: green while
tracking, grey while paused. Hover it for the status and data folder. Left-click it to open
the dashboard (served by the server task). Right-click it for:

- Game Tracker: opens the dashboard, as the left click;
- Pause / Resume: pausing closes the open sessions and stops tracking, the process
  keeps running and does nothing until resumed. Resuming starts new sessions right away;
- Open log: `<data folder>\logs\poller.log`.

## Frontend

`frontend/` — Vue 3 + Vite + TypeScript, served at `/`. Needs a one-off
`npm install && npm run build` (see `frontend/README.md`).

## Installer

`installer/` — Inno Setup, on the bundle built by `scripts/build_bundle.ps1` (the
embeddable Python, the pinned packages, the code and the built frontend), released by
GitHub Actions on a `vX.Y.Z` tag (`.github/workflows/release.yml`). See `docs/install.md`.


## Architecture notes

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 500}}}%%
flowchart TD
    windows["Windows: Alt+Tab windows, foreground window, last input"]
    poller["<b>Poller</b> · python -m poller<br/>GameSessionRegistry: one GameSession per open app, in memory<br/>each poll counts the time since the previous one as active,<br/>idle or background (time.monotonic()), then upserts every<br/>open session in one transaction<br/>a pause or a gap between polls (sleep) ends open sessions"]
    db[("<b>SQLite</b>, WAL journal · #lt;data folder#gt;\database\game_tracker.db<br/>game_session: app_id, started_at, last_updated_at,<br/>active and idle seconds, is_foreground_window, is_idle")]
    backend["<b>Backend</b> · FastAPI<br/>/api/ongoing: open sessions = updated in the last 2 polls<br/>/api/summary, /api/timeseries: seconds per app over a range<br/>/api/apps: the Apps page, its PUTs set a name and tags<br/>/api/tag-groups, /api/tags: the Tags page, create, rename, delete<br/>/api/apps/{id}/icon: an app's icon<br/>also serves the built frontend at /"]
    frontend["<b>Frontend</b> · Vue<br/>usePolling: the last response, and reconciledAt<br/>between fetches, live values tick locally:<br/>shown = backend value + (now - reconciledAt), at 1 Hz"]

    windows -- "read every 1 s" --> poller
    poller -- "upsert: one row per session" --> db
    db -- "SQL, writes only the names and tags set on the Apps and Tags pages" --> backend
    backend -- "JSON, fetched every 30 s" --> frontend
    poller -. "POST /api/events: focus or idle changed" .-> backend
    backend -. "SSE: sessions-changed, refetch now" .-> frontend
```

Voluntarily no ORM on this project to keep it simple. 
The poller inserts to the DB directly, the backend queries it directly with SQL to serve the data.
At this stage of the project, I'm not expecting complex models. We're mainly playing with time series. 
The complexity is in the poller that reads system data to infer sessions.

Pros : No need to bother with sqlalchemy, alembic, sqlmodel. 
Cons : Hand-written migrations, doesn't scale well.

