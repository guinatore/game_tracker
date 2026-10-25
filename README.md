# game_tracker
Check how much you've played your games per day - What steam and windows won't tell you natively

## Vision of this project
Lightweight utilitary to track and report on app usage. 
- [x] Record app sessions in a local db 
- [x] Track activity per session
- [ ] Track idle time per session
- [ ] Resolve app name and icon
- [x] Monitor the ongoing session
- [x] Monitor the top apps
- [ ] Dynamic dashboard filters
- [ ] Automatically launches on startup
- [ ] One-click install

## Dev Installation & Run

Setup a venv `python -m venv .venv`

Activate it `source .venv/bin/activate` (Mac/Linux) `.venv\Scripts\activate` (Windows)

Setup packages `pip install -r requirements.txt`

Setup DB : Install sql lite here https://www.sqlite.org/download.html add it to your path

Run poller : `python -m poller.poller`

Run backend : `fastapi dev`

Visit `localhost:8000`

### Data folder

Everything an instance writes lives in its data folder, and at most one poller per
data folder can run. The data folder is the project folder by default, or the one given
by `--data-dir` (poller and prod server) or `GAME_TRACKER_DATA_DIR` (poller, prod server
and `fastapi dev`).

- DB: `<data folder>\database\game_tracker.db`
- Logs: `<data folder>\logs\poller.log` and `server.log` (prod server only, `fastapi dev`
  logs to its terminal), info level and above. The per-poll debug output only shows
  in a terminal.
- One poller per data folder: a second one on the same folder exits immediately.
- Prod server, as the startup task runs it: `python -m backend.server` (no reload, no
  access log), on `localhost:8765` (`--port` to change). It only reads the DB, so it
  needs no lock: a second one on the same port fails to bind and exits.
- Browse another instance's data from a dev backend:
  `$env:GAME_TRACKER_DATA_DIR = "<data folder>"; fastapi dev`

### Launch the poller at logon

`.\scripts\install_startup.ps1` registers a Task Scheduler task (`GameTrackerPoller`)
that runs the poller from this checkout's venv, with no console window, at every logon.
It is re-triggered every 5 minutes, which relaunches the poller if it crashed.
No admin rights needed. Re-run it after moving the project, `-Uninstall` to remove it.

This is the real instance: its data folder is `%LOCALAPPDATA%\GameTracker`
(`-DataDir` to change), so a dev poller run from a terminal records to the project
folder at the same time.

### Frontend

`frontend/` — Vue 3 + Vite + TypeScript, served at `/`. Needs a one-off
`npm install && npm run build` (see `frontend/README.md`).


## Architecture notes

Voluntarily no ORM on this project to keep it simple. 
The poller inserts to the DB directly, the backend queries it directly with SQL to serve the data.
At this stage of the project, I'm not expecting complex models. We're mainly playing with time series. 
The complexity is in the poller that reads system data to infer sessions.

Pros : No need to bother with sqlalchemy, alembic, sqlmodel. 
Cons : Manual migrations, doesn't scale well.


# run locally 
c:/Users/pacze/Documents/projects/game_tracker/.venv/Scripts/Activate.ps1
fastapi dev
python -m poller.poller 