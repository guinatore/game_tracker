# One-click install: the choices

Written on 2026-12-23, before any of it is built. The goal: a user clicks one installer,
and the poller and the server run at every logon, as `scripts/install_startup.ps1` sets
them up today. Second goal: updating is one click too, but only when the user asks.

Today a user needs git, Python 3.13, a venv, Node and `npm install`, then runs
`install_startup.ps1`, which deploys a git worktree. None of this can be on the
machine of a user who wants one click.

## What the user gets

**A build, never the repo.** The installer holds a whitelist, so the rest of the repo
can't end up in it:

```
python\           the embeddable Python, with the runtime requirements in its site-packages
poller\  backend\  database\
frontend\dist\    built by CI (556 KB on 2026-12-23)
```

`scripts/`, `debug/`, `docs/`, `frontend/src`, `node_modules` and `todo.md` are never
copied. The runtime imports only fastapi, pydantic, uvicorn, psutil, pywin32, pystray and
Pillow (checked on 2026-12-23 with a grep of the imports of `poller/`, `backend/` and
`database/`). The repo's folders need no change: the bundle keeps their layout, so
`backend/main.py` still finds `frontend/dist` next to it.

- Code: `%LOCALAPPDATA%\Programs\GameTracker`, replaced at each update.
- Data: `%LOCALAPPDATA%\GameTracker`, as today, so an update or an uninstall never
  touches the DB.
- Startup: the two logon tasks of today, same names. Why tasks and not services: the
  docstring of `install_startup.ps1`.

## Python: the embeddable package

python.org ships a zip with `python.exe`, `pythonw.exe` and the standard library,
"intended for acting as part of another application" (docs.python.org, "The embeddable
package"). The tasks run `pythonw -m poller --data-dir …` from it, as they run the venv's
today. So the installed app runs the code exactly as dev does: same logs, same
`-X importtime`.

Its `._pth` file ignores the registry and the environment variables, and skips `site`
unless the file lists `import site`. The build adds that line, so that `site-packages`
and pywin32's `.pth` are found. Step 4 of the plan checks that it works.

The venv's `python.exe` is a launcher that starts the real Python: each task runs two
processes today. The embeddable `pythonw.exe` should be one process per task. Step 4
measures startup time and RAM against the venv.

Left out:

- **PyInstaller, one-file mode.** The exe unpacks itself at every start: "it creates a
  temporary folder" `_MEIxxxxxx`, which it deletes at exit, and keeps after a crash
  (pyinstaller.org, "Operating mode", read on 2026-12-23). So: both processes would
  unpack at every logon and every watchdog relaunch.
- **PyInstaller, one-folder mode.** No unpacking, but the code runs frozen (`sys.frozen`,
  its own import system), so it behaves slightly differently from dev. Its launcher is
  often flagged by antivirus tools, which is bad for two processes running all day. That
  last point comes from memory: the PyInstaller page doesn't mention it.

To check in step 4: whether the embeddable `python.exe` is signed by the Python Software
Foundation (`Get-AuthenticodeSignature`). A signed binary is less likely to be flagged.

## Installer: Inno Setup

A build tool, like Vite: it runs only when an installer is built, never on the user's
machine. One `.iss` script lists the files, where they go, and the commands to run
after: Inno turns it into a single `setup.exe`. It also gives (from memory, checked in
step 5):
- an uninstaller in "Apps & features", which deletes only the files it installed;
- replacing files that a running process has open;
- a Start menu shortcut.

`PrivilegesRequired=lowest` installs it with no admin rights, as the tasks are today:
"Setup will not request to be run with administrative privileges" (jrsoftware.org,
"[Setup]: PrivilegesRequired").

Version: 7.1.1, the current stable one on 2026-12-23. GitHub's Windows runners come with
6.7.1 (runner-images, windows-2022 and windows-2025 READMEs, read on 2026-12-23), so CI
installs 7.1.1 itself: local builds and CI builds use the same version.

The installer is unsigned, so Windows SmartScreen warns once ("More info", then "Run
anyway"). A code-signing certificate costs money every year; with a few users, the
warning is accepted, and each release's notes say what to click, as timescope's and
ActivityWatch's do.

Smart App Control, on Windows 11, does worse: it blocks unsigned executables, with no
"Run anyway" (ActivityWatch issue #1558, about v0.14.2). From memory, to check: it is
on only on some fresh Windows 11 installs, and once turned off it stays off. The
installer gets tested on a machine where it is on, if one can be found; otherwise the
release notes say it.

Left out:

- **An installer that sets up Python and Node, then builds the frontend.** Node is only
  needed to build `frontend/dist`, and those files don't change after the build: building
  in CI means Node never reaches the user's machine. On the user's machine, the builds
  would take minutes, need the network, and could fail on another Python already on the
  PATH.
- **Our own wizard in PowerShell.** It can't run in one click: the user extracts a zip
  first, and the execution policy blocks downloaded scripts unless a `.cmd` starts them
  with `-ExecutionPolicy Bypass`. And it would redo by hand what Inno already does:
  the uninstall entry, files in use, upgrades.
- **NSIS**: the same role as Inno, with a script language that is harder to read.
- **WiX (MSI)**: lots of XML, a steeper start.
- **MSIX**: needs a signing certificate.
- **winget**: not instead of an installer, but on top of one, later:
  `winget install GameTracker` downloads that same `setup.exe` from a manifest sent to
  Microsoft's winget repo.

## Where the installer comes from: GitHub Releases

Pushing a tag `vX.Y.Z` runs a GitHub Actions workflow on Windows:
1. `npm ci` and `npm run build`;
2. it downloads the embeddable Python and pip-installs the pinned runtime requirements
   into it;
3. it copies the whitelist;
4. it runs Inno Setup, and attaches `GameTrackerSetup-X.Y.Z.exe` to the release, with
   its SHA-256 checksum.

The repo stays private until the whole chain works. Until then:
- the maintainer downloads the installer with `gh release download`;
- the tray's update check can't work, because a private repo's releases need a login.

The cost on a private repo: $12 of compute a month on the free plan, about 1,200
minutes of a Windows runner at $0.010 a minute. Public repos are free (docs.github.com,
"GitHub Actions billing", read on 2026-12-23).

## Updates: one click, only when the user asks

There is no background check. Nothing contacts the network unless the user clicks, so
the tool stays local and offline.
1. The tray has a "Check for updates" item.
2. On a click, the tray reads GitHub's `releases/latest` and compares its version with
   the running one. `urllib` is imported inside that handler only, so the poller pays
   nothing until the click.
3. If a newer version exists, "Install vX.Y.Z" downloads the installer to a temp folder,
   checks it against the release's SHA-256, and starts it detached with `/VERYSILENT`.
4. The installer stops both tasks, replaces the files and restarts the tasks.
5. The migrations run at the next poller start, after its start backup
   (`database/snapshot.py`).

Left out: **a daily check in the background**, with a banner in the dashboard. One HTTPS
request a day is cheap, but the tool would then contact GitHub without the user asking.

## The dashboard: in the browser

The tray opens `http://localhost:<port>` in the default browser, as today. ActivityWatch
(`localhost:5600`, its default edition) and Syncthing (`localhost:8384`) do the same. A
closed dashboard costs nothing: a tab costs 40 to 65 MiB, and only while it is open
(`docs/cost.md`). It needs no other runtime, and it can be bookmarked.

Left out, for now: **a window of its own**. Both projects got one later, around the
same web UI: aw-tauri, a Tauri window "navigated to http://localhost:{port}/", still
experimental; SyncTrayzor, made by the community, with "a built-in web browser". From
Python, the cheapest way is pywebview: a new dependency, not measured yet, which renders
with WebView2 on Windows. The WebView2 runtime "will be included as part of the Windows
11 operating system", but Microsoft says to check that it is there (learn.microsoft.com,
"Distribute your app and the WebView2 Runtime", read on 2026-12-23). The tray would open
the window, and closing it would free its memory. It changes neither the server nor the
installer, so it can come after the first release.

## The server's port: chosen at install time

Today the port is 8765, hard-coded in `database/config.py` and in the task command lines.
When another program holds it:
- the server can't bind it and exits;
- the poller sends its events to that other program;
- the tray opens that other program's page.

AnkiConnect, an add-on of the flashcard app Anki, listens on 127.0.0.1:8765 by default
(its README, read on 2026-12-23).

The plan: the installer picks the first free port from 8765 upward, once, and writes it to
a settings file in the data folder. The server, the poller and the tray read it from
there, which replaces today's two copies. If another program takes the port later, the
server fails loudly, as now.

Left out: **a free port at each start**. Bookmarks would break, and the three processes
would need a file to learn the port of the moment.

## Testing without touching prod

| Risk | What protects prod |
|---|---|
| The installer, run on the maintainer's account | Its data folder is prod's, and it takes over the tasks. It is tested in a second Windows user account: tasks, `%LOCALAPPDATA%` and the install are per user. Windows 11 Home has no Windows Sandbox and no Hyper-V. |
| The bundle | Run by hand, with `--data-dir %TEMP%\…` and another port, without registering tasks. One poller per data folder, so it runs next to prod as a dev poller does. |
| A bundle run without `--data-dir` | Its data folder is then the bundle's own folder, never prod's. |
| A newer migration on prod | The older code refuses to start, loudly (`MigrationMismatch` in `database/migrations.py`): tracking stops until a backup is restored. |
| Two accounts logged in at once | The port is per machine: the second server can't bind 8765. |

Before testing, the maintainer's prod DB and its backups were copied outside the data
folder (`Documents\game_tracker_backup`, 2026-12-23).

## Moving an existing install to the installer

1. `.\scripts\install_startup.ps1 -Uninstall`, from the checkout. It unregisters the
   tasks and removes the worktree; the DB and the logs stay.
2. Run the installer. It uses the same data folder: the DB and its backups carry over.

The order matters: run after the installer, `-Uninstall` would unregister the
installer's tasks, which have the same names. The users get these two steps with the
first release.

## How other tools do it

Read on 2026-12-23: each project's README, its packaging files and its docs. A blank
cell: not found in what was read.

| Project | Stack | Installer | Admin | Starts at logon with | Updates |
|---|---|---|---|---|---|
| timescope | Electron, SQLite, tray | NSIS (electron-builder), unsigned | No | A "Start with Windows" setting | A "Check for updates" button: it "never checks in the background" |
| ActivityWatch | Python, web UI, tray | PyInstaller and Inno Setup, unsigned | No (`PrivilegesRequired=lowest`) | The Startup folder (installer), a `Run` registry key (tray) | None in the classic build; on winget |
| Ollama | Go | Inno Setup, into `{localappdata}\Programs` | No | | Downloads its updates |
| Syncthing's community installer | Go | Inno Setup | No, by default | A scheduled task | Syncthing's own, every 12 h, can be turned off |
| PowerToys | C# | WiX (an EXE around an MSI) | Per user or all users | A "Run at startup" setting | In the background, on by default, can be turned off |
| LocalSend | Flutter | EXE, MSIX or zip | | | None: "download the app either from an app store or from a package manager" |

What it confirms:
- Inno Setup, per user, in `%LOCALAPPDATA%\Programs`: Ollama's script does exactly that.
  ActivityWatch's CI installs Inno itself (`choco install innosetup`), as planned here.
- Updates on a click only: timescope made the same choice.
- A scheduled task: Syncthing's installer does the same. The Startup folder and the
  `Run` key start the app once; the tasks also relaunch it after a crash.
- Leaving PyInstaller out: ActivityWatch, the closest to this project, has a series of
  antivirus false-positive reports on its Windows builds (#140, #625, #791, #797, and
  #181 "Submit false positives to antivirus vendors", open since 2018). Only their
  titles were read: PyInstaller isn't proven to be the cause of each.

## Before the repo goes public

- A `LICENSE` file. With none, public code is "all rights reserved": it can be read, not
  reused.
- The installer ships the licence files of the Python and packages it bundles.
- The emails in the git history become public: accepted on 2026-12-23. The history holds
  no DB, log or secret file, and no file over 500 KB (checked the same day).

## The plan, one MR each

1. Split and pin the requirements: runtime in `requirements.txt`, dev tools in
   `requirements-dev.txt` (`todo.md`, "dev tools in the venv"). `fastapi[standard]`
   pulls in `fastapi-cli` (and through it `fastapi-cloud-cli`, `sentry_sdk`, `rich`,
   `typer`), `httpx`, `jinja2`, `email-validator`, `python-multipart`: none of them is
   imported by the app (fastapi's metadata, 2026-12-23).
2. A version number, which the poller logs instead of `git log`: users have no git.
3. `install_startup.ps1` split in two: deploying origin/main to a worktree (the
   maintainer's), and registering the two tasks (shared with the installer).
4. `scripts/build_release.ps1` builds the bundle in a temp folder, tested next to prod.
5. The Inno script and the CI workflow, tested in a second user account.
6. "Check for updates" in the tray.
7. The port chosen at install time.

Then the repo goes public, and the tray's update check gets tested.
