# One-click install: the choices

Written on 2026-12-23, before any of it is built. The goal: a user clicks one installer,
and the poller and the server run at every logon, as `scripts/install_startup.ps1` sets
them up today. Second goal: updating is one click too, but only when the user asks.

Today a user needs git, Python 3.13, a venv, Node and `npm install`, then runs
`install_startup.ps1`, which deploys a git worktree. None of this can be on the
machine of a user who wants one click.

How other trackers and tray tools do it: `docs/other-tools.md`.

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
  docstring of `installer/startup_tasks.ps1`.

## Python: the embeddable package

python.org ships a zip with `python.exe`, `pythonw.exe` and the standard library,
"intended for acting as part of another application" (docs.python.org, "The embeddable
package"). The tasks run `pythonw -m poller --data-dir …` from it, as they run the venv's
today. So the installed app runs the code exactly as dev does: same logs, same
`-X importtime`.

Its `._pth` file ignores the registry and the environment variables, and skips `site`
unless the file lists `import site`. The build (`installer/build_bundle.ps1`) adds that
line, so that `site-packages` and pywin32's `.pth` are found, and `..`, the bundle's root,
where the app's packages are.

The venv's `python.exe` is a launcher that starts the real Python: each task runs two
processes today; the bundle's, one. Measured on 2026-12-24, the bundle against the venv,
each on an empty data folder, medians of 3 alternating runs:

| | venv | bundle |
|---|---|---|
| The server answers after | 0.52 s | 0.52 s (1.04 s at the very first start, which compiles the app's code) |
| The poller's first poll ends after | 0.27 s | 0.27 s |
| The server's memory (private bytes) | 45.0 MiB | 42.4 MiB |
| The poller's memory | 24.6 MiB | 23.8 MiB |
| Processes per task | 2 | 1 |

The bundle weighs 73 MB: Python 21.6 MB, the packages 50.8 MB (Pillow 15.4 MB; their
`.pyc`, 11.5 MB, spare the first start a compilation), the app 0.6 MB.

Left out:

- **PyInstaller, one-file mode.** The exe unpacks itself at every start: "it creates a
  temporary folder" `_MEIxxxxxx`, which it deletes at exit, and keeps after a crash
  (pyinstaller.org, "Operating mode", read on 2026-12-23). So: both processes would
  unpack at every logon and every watchdog relaunch.
- **PyInstaller, one-folder mode.** No unpacking, but the code runs frozen (`sys.frozen`,
  its own import system), so it behaves slightly differently from dev. ActivityWatch,
  which ships with it, has a series of antivirus false-positive reports
  (`docs/other-tools.md`): bad for two processes running all day.

The embeddable `python.exe`, `pythonw.exe`, `python313.dll` and the standard library's
compiled modules are signed by the Python Software Foundation (`Get-AuthenticodeSignature`,
3.13.17, 2026-12-24). A signed binary is less likely to be flagged.

## Installer: Inno Setup

A build tool, like Vite: it runs only when an installer is built, never on the user's
machine. One `.iss` script (`installer/game_tracker.iss`) lists the files, where they go,
and the steps to run: Inno turns it into a single `setup.exe`, with an uninstaller in
"Apps & features", which deletes only the files it installed.

The tasks run the files of the install folder, so an update stops and removes them before
it copies the new files, then registers them again and starts them
(`installer/startup_tasks.ps1`, both times). The uninstaller removes them first, and ends
with a message saying where the data folder stays. A failed step shows the script's
output and stops the install. Python writes nothing in the install folder: the build
compiles the app's bytecode in advance. The installer and its entry in "Apps & features"
show the tray's green disc, which the build saves as an `.ico`.

`PrivilegesRequired=lowest` installs it with no admin rights, as the tasks are today:
"Setup will not request to be run with administrative privileges" (jrsoftware.org,
"[Setup]: PrivilegesRequired"). Ollama's installer is set up the same way.

The releases are unsigned: see "Signing".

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

## Building the installer: on GitHub, and on the maintainer's PC

**A release is built by GitHub, never on the maintainer's PC.** Pushing a tag `vX.Y.Z`
runs a GitHub Actions workflow on one of GitHub's Windows machines (a runner), a fresh
one at each run:
1. it downloads the embeddable Python and pip-installs the pinned runtime requirements
   into it;
2. it copies the whitelist;
3. it builds the frontend into the bundle (`npm run build`);
4. it runs Inno Setup, and attaches `GameTrackerSetup-X.Y.Z.exe` to the release, with
   `installer/release_notes.md` as its text.

Steps 1 to 4 are `installer/build_bundle.ps1 -Iscc <ISCC.exe>`, the same on both machines.
`.github/workflows/release.yml` adds the release, and the runner's tools before step 1: a
venv, for its pip, and `npm ci`, which installs the frontend's packages as
`package-lock.json` pins them. A release: a commit sets `VERSION` to X.Y.Z, then the tag
vX.Y.Z is pushed on it. The workflow refuses a tag that doesn't match `VERSION`.

The app doesn't depend on where the installer is built: the tray's update reads whatever
installer the release holds. Building on GitHub makes each release from the tagged
commit alone, on a fresh machine, and SignPath would need it: "a valid, automated build
resulting from the source code" (signpath.org/terms, read on 2026-12-25).

A build on the maintainer's PC uses the checkout's own setup instead: the venv's pip and
its Python version (3.13), not its packages; and `frontend\node_modules` as it is, so
after a change to `package-lock.json`, `npm ci` first.

Inno Setup version: 7.1.1, the current stable one on 2026-12-23. The runners come with
6.7.1 (runner-images, windows-2022 and windows-2025 READMEs, read on 2026-12-23), so the
workflow installs 7.1.1 on the runner at each run.

**The maintainer installs Inno Setup 7.1.1 only to build an installer on their own PC**:
while writing or changing the `.iss`, or to test an installer without pushing a tag. A
release doesn't need it. Same version as the workflow, so both build the same installer.
Where to download it, and the command: `README.md`, "Release bundle and installer".

The repo stays private until the whole chain works. Until then:
- the maintainer downloads the installer with `gh release download`;
- the tray's update check can't work, because a private repo's releases need a login.

The cost on a private repo: $12 of compute a month on the free plan, about 1,200
minutes of a Windows runner at $0.010 a minute. Public repos are free (docs.github.com,
"GitHub Actions billing", read on 2026-12-23).

## Signing

The releases are unsigned. Two protections of Windows react to that:
- **SmartScreen** warns once: "More info", then "Run anyway". Each release's notes say
  what to click. Signing doesn't remove the warning: a signed file still warns until its
  publisher has a reputation, which "can take several weeks and hundreds of clean
  installs from a wide audience" (learn.microsoft.com, "SmartScreen reputation"). With a
  few users, the warning would likely stay.
- **Smart App Control**, on Windows 11, blocks unsigned executables, with no "Run
  anyway". "There is currently no way to bypass Smart App Control protection for
  individual apps": the user can only turn it off for the whole machine. A valid
  signature lets the app run: "If the app has a valid signature, Smart App Control will
  let it run" (support.microsoft.com, "Smart App Control Frequently Asked Questions").
  It starts in an evaluation mode and turns itself off for the users it would get in the
  way of; how many machines enforce it isn't published. It is off on the maintainer's
  PC (`VerifiedAndReputablePolicyState` = 0 in the registry, 2026-12-23). ActivityWatch
  is blocked by it: `docs/other-tools.md`.

So signing is mostly for Smart App Control. It isn't planned for now: SignPath declined
the project in December 2026, as not popular enough. Two routes are kept for later, and
both need a public project: apply to SignPath again if the project gets popular, or pay
for Certum.

| Route | Cost | Publisher shown | Catch |
|---|---|---|---|
| SignPath Foundation | Free for open source | "SignPath Foundation" | A popular enough project, an OSI licence, a release that already exists, a manual approval per release, a code signing policy page, MFA for each member |
| Certum Open Source Code Signing | €49 (cloud) or €69 (smart card and reader), the first year | The maintainer's name, after "Open Source Developer" | ID documents |

Left out:
- **Microsoft Artifact Signing** (formerly Trusted Signing, about $9.99 a month):
  "Individuals: USA and Canada only".
- **An OV or IV certificate**: $129 a year and up, plus a hardware key or a cloud
  subscription.
- **An EV certificate**: $400 a year and up, and since 2024 it no longer skips the
  SmartScreen reputation.

A certificate issued since 1 March 2026 lasts at most 460 days (CA/Browser Forum), so a
paid route renews about once a year. Prices and conditions read on 2026-12-23 on
signpath.org, shop.certum.eu, ssl.com and learn.microsoft.com ("Code signing options").

Open question: does Smart App Control also check the DLLs that a signed program loads?
`pythonw.exe`, `python313.dll` and the standard library's DLLs are signed by the Python
Software Foundation (checked on the python.org install, 2026-12-23). The packages'
compiled files are not: `PIL\_imaging.pyd`, `psutil`, `pydantic_core`, pywin32's DLLs.
If it does, those files need our signature too, and SignPath may refuse files that
weren't "built from source code in a verifiable way". Testing it needs a machine where
Smart App Control enforces: the setting covers the whole machine, so a second user
account can't test it.

## Updates: one click, only when the user asks

There is no background check. Nothing contacts the network unless the user clicks, so
the tool stays local and offline. timescope made the same choice.
1. The tray has a "Check for updates" item.
2. On a click, the tray reads GitHub's `releases/latest` and compares its version with
   the running one (`poller/update.py`). That module is imported at the first click
   only: 18 ms and 2.7 MiB, mostly `ssl`, which the poller keeps from then on
   (2026-12-24).
3. If a newer version exists, the item becomes "Install 0.2.0". It downloads the
   installer to `%TEMP%\GameTrackerSetup.exe`, checks it against the SHA-256 that GitHub
   computed at its upload (the asset's `digest`, in the same answer as its link), checks
   its signer once the releases are signed (above), and starts it detached with
   `/VERYSILENT`. The SHA-256 catches a damaged download or a file changed on its way, not
   a file replaced on GitHub: GitHub then computes the new file's. The installer stops the
   poller's task, and Task Scheduler ends the processes of a stopped task, but not a
   detached child: a test on a task running the bundle's `pythonw` showed the child
   still running after the stop (2026-12-24).
4. The installer backs the DB up with the installed version (`database.snapshot`),
   stops both tasks, replaces the files and restarts the tasks. A failed backup stops
   the update before it changes anything.
5. The migrations run at the next poller start, after its start backup
   (`database/snapshot.py`).

Left out: **a daily check in the background**, with a banner in the dashboard. One HTTPS
request a day is cheap, but the tool would then contact GitHub without the user asking.

## The dashboard: in the browser

The tray opens `http://localhost:<port>` in the default browser, as today, and as
ActivityWatch and Syncthing do. A closed dashboard costs nothing: a tab costs 40 to
65 MiB, and only while it is open (`docs/cost.md`). It needs no other runtime, and it
can be bookmarked.

Left out, for now: **a window of its own**. ActivityWatch and Syncthing both got one
later, around the same web UI. From Python, the cheapest way is pywebview: a new
dependency, not measured yet, which renders with WebView2 on Windows. The WebView2
runtime "will be included as part of the Windows 11 operating system", but Microsoft
says to check that it is there (learn.microsoft.com, "Distribute your app and the
WebView2 Runtime", read on 2026-12-23). The tray would open the window, and closing it
would free its memory. It changes neither the server nor the installer, so it can come
after the first release.

## The server's port: chosen at install time

A fixed port, as the git deploy's 8765, fails when another program holds it:
- the server can't bind it and exits;
- the poller sends its events to that other program;
- the tray opens that other program's page.

AnkiConnect, an add-on of the flashcard app Anki, listens on 127.0.0.1:8765 by default
(its README, read on 2026-12-23).

The installer chooses the port at its first install: the first one from 8765 that no
program listens on, on any address (`installer/game_tracker.iss`, `FreePort`). Checking
only that 127.0.0.1 can be bound isn't enough: a program listening on 0.0.0.0 or `::`
lets the server bind 127.0.0.1, but a browser's `localhost` can resolve to `::1` and reach
that program. Tested on 2026-12-24 with sockets held on the three addresses: a bind on
127.0.0.1 succeeded next to the last two, and the listener table showed all three.

The port goes in the two task command lines (`--port`, `--server-port`), and the tray
opens the port its poller notifies. Inno saves it with the install (`SetPreviousData`), and
the next install reads it back, so an update keeps it and bookmarks still work. If another
program takes the port later, the server fails loudly, as now.

Left out: **a settings file in the data folder**, read by the server, the poller and the
tray. The command lines already carry the port, and Inno already remembers a value from
one install to the next.

Left out: **a free port at each start**. Bookmarks would break, and the three processes
would need a file to learn the port of the moment.

## Testing without touching prod

| Risk | What protects prod |
|---|---|
| The installer, run on the maintainer's account | Its data folder is prod's, and it takes over the tasks. It is tested in a second Windows user account: tasks, `%LOCALAPPDATA%` and the install are per user. Windows 11 Home has no Windows Sandbox and no Hyper-V. |
| The bundle | Run by hand, with `--data-dir %TEMP%\…` and another port, without registering tasks. One poller per data folder, so it runs next to prod as a dev poller does. |
| A bundle run without `--data-dir` | Its data folder is then the bundle's own folder, never prod's. |
| A newer migration on prod | The older code refuses to start, loudly (`MigrationMismatch` in `database/migrations.py`): tracking stops until a backup is restored. |
| Two accounts logged in at once | The port is per machine. The second account's installer skips the first one's port if its server runs at that time, else the second server can't bind it. |
| Two accounts that both install it | Not supported for now: task names are per machine, not per account, so the second install fails or takes the first one's tasks (not tested, 2026-12-24). A fix: the user's name in the task names. |

## Moving an existing install to the installer

1. In the checkout, `git pull`, then `.\installer\startup_tasks.ps1 -Remove`. It stops
   and removes the tasks; the DB and the logs stay. Pulled first, the checkout has no
   deploy script left to run by mistake.
2. Run the installer. It uses the same data folder: the DB and its backups carry over.
3. Optional, the old code's worktree: delete its `node_modules` junction alone, then the
   worktree. `git worktree remove` alone would follow the junction into the checkout's
   `node_modules`.
   ```powershell
   [IO.Directory]::Delete("$env:LOCALAPPDATA\GameTracker\app\frontend\node_modules")
   git worktree remove --force "$env:LOCALAPPDATA\GameTracker\app"
   ```

The order matters: run after the installer, `-Remove` would remove the installer's
tasks, which have the same names. Without step 1, the installer refuses: it finds the
tasks with nothing of its own installed. The users get these steps with the first
release.

## Before the repo goes public

- A `LICENSE` file: MIT, chosen on 2026-12-24. With none, public code is "all rights
  reserved": it can be read, not reused. The installer ships it with the app.
- The installer ships the licence files of the Python and packages it bundles: Python's
  `python\LICENSE.txt`, and each package's, in its `dist-info` folder, where pip puts
  them (checked on 2026-12-24).
- The emails in the git history become public: accepted on 2026-12-23. The history holds
  no DB, log or secret file, and no file over 500 KB (checked the same day).
