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

### Launch the poller at logon

`.\scripts\install_startup.ps1` registers a Task Scheduler task (`GameTrackerPoller`)
that runs the poller from this checkout's venv, with no console window, at every logon.
It is re-triggered every 5 minutes, which relaunches the poller if it crashed.
No admin rights needed. Re-run it after moving the project, `-Uninstall` to remove it.

### Real and dev instances

An instance is a data folder (DB + logs) and the processes using it. Two instances
run side by side as long as their data folders differ:

| | Real (startup task) | Dev (terminal) |
|---|---|---|
| Data folder | `%LOCALAPPDATA%\GameTracker` (`-DataDir` to change) | the project folder |
| DB | `<data folder>\database\game_tracker.db` | `database\game_tracker.db` |
| Logs | `<data folder>\logs\poller.log` | `logs\poller.log` |

- Pick the data folder with `--data-dir` (poller) or `GAME_TRACKER_DATA_DIR` (poller and backend).
- One poller per data folder: a second one on the same folder exits immediately.
- Browse the real data from a dev backend:
  `$env:GAME_TRACKER_DATA_DIR = "$env:LOCALAPPDATA\GameTracker"; fastapi dev`

### Frontend

Two frontends coexist :

- `frontend_vue/` — Vue 3 + Vite + TypeScript, served at `/`. Needs a one-off
  `npm install && npm run build` (see `frontend_vue/README.md`).
- `frontend/` — the original plain HTML/JS, kept reachable at `/legacy`.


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