# How other trackers and tray tools do it

Read on 2026-12-23, for the one-click install (`docs/install.md`): each project's README,
its packaging files, its docs and its release notes. Only what was read is written here;
a blank cell means not found in what was read.

The projects:
- **timescope**: a Windows time tracker. Electron, React, SQLite, a tray icon.
  https://github.com/EnesAhmet10000/timescope
- **ActivityWatch**: an activity tracker, the closest to this project: Python, a local
  server with a web UI, a tray icon. Its classic edition is aw-qt; aw-tauri is an
  experimental one. https://github.com/ActivityWatch/activitywatch
- **Tockler**: a time tracker. Electron. https://github.com/MayGo/tockler
- **Ollama**, **Syncthing**, **PowerToys**, **LocalSend**: tray tools that run in the
  background, not trackers.

## Installing and updating

| Project | Installer | Admin rights | Starts at logon with | Updates |
|---|---|---|---|---|
| timescope | NSIS (electron-builder), unsigned | No: "a per-user installer (no admin rights required)" | A "Start with Windows" setting | A button only (below) |
| ActivityWatch | PyInstaller, then Inno Setup, unsigned | No: `PrivilegesRequired=lowest` | A Startup folder shortcut (installer); a `Run` registry key (tray checkbox) | None in the classic edition; on winget |
| Tockler | NSIS or MSI (electron-builder) | The MSI: yes (`perMachine: true`) | A `Run` registry key (inferred from a comment) | electron-updater, from GitHub Releases; not the MSI |
| Ollama | Inno Setup, into `{localappdata}\Programs` | No: "does not require Administrator" | | It downloads its updates |
| Syncthing | No official one. A community installer: Inno Setup | No, by default | A scheduled task at logon | Syncthing's own, every 12 h, can be turned off |
| PowerToys | WiX: an EXE around an MSI | Two versions: per user or all users | A "Run at startup" setting | In the background, "enabled by default", can be turned off |
| LocalSend | EXE, MSIX or zip | | | None: "download the app either from an app store or from a package manager" |

- **timescope's updates** match the choice of `docs/install.md`: "Settings → Updates →
  Check for updates", and "the app only contacts the internet when *you* press the
  button. It never checks in the background." The update installs from the app.
- **Checksums**: timescope's releases attach the installer's SHA-256.
- **Signing**: none of the seven says its Windows binaries are signed. timescope's and
  ActivityWatch's release notes tell the user what to click when SmartScreen warns:
  "More info → Run anyway".
- **Smart App Control** blocks ActivityWatch's unsigned executables on Windows 11:
  below.
- **Antivirus false positives** on ActivityWatch's Windows builds: #140 (2017), #625,
  #791 (Norton flags aw-qt), #797 (VirusTotal flags v0.12), and #181 "Submit false
  positives to antivirus vendors", open since 2018. Only their titles were read:
  PyInstaller isn't proven to be the cause of each.
- **CI**: ActivityWatch's release workflow installs Inno Setup itself
  (`choco install innosetup`), then builds the installer.
- **winget**: ActivityWatch, LocalSend and PowerToys are on it.

### ActivityWatch and Smart App Control

Read on 2026-12-23: issues #1558 and #632, and PRs #1092 and #1648.

- **#1558** (14 Nov 2026): on Windows 11 25H2 with Smart App Control on, v0.13.2 runs
  and v0.14.0 to v0.14.2 are blocked: `aw-server.exe` is "NotSigned". The user would
  rather not turn it off: "Disabling Smart App Control would reduce protection for the
  entire system". The maintainer closed it as a duplicate of #632, with no workaround.
- **#632**, "Code sign the Windows releases", open since 2021. The maintainer:
  "Microsoft has multiple times refused our application for a code signing cert". The
  route chosen is SignPath Foundation. Its terms ask, because the app checks GitHub for
  updates by itself, for a privacy note in the installer and an option there to turn the
  check off: done in PR #1648 (open on 18 Dec 2026). On 18 Dec 2026 the application was
  "ready for an owner to submit": no certificate yet, no date.
- **PR #1092** adds signing to the CI with a certificate file. It has been approved since
  November 2024 and waits for a certificate.

Why v0.13.2 still runs isn't said. Microsoft's page gives a likely cause: Smart App
Control blocks unsigned files "unless the file has a positive reputation"
(learn.microsoft.com, "SmartScreen reputation"), which an older release installed by many
people may have.

## The UI: in the browser, or a window of its own

| Project | In the browser | A window of its own |
|---|---|---|
| ActivityWatch | `http://localhost:5600`. This classic edition "remains the default" | aw-tauri, experimental: a Tauri window "navigated to http://localhost:{port}/", the same web UI |
| Syncthing | `http://localhost:8384`, opened at start | SyncTrayzor, made by the community: "a built-in web browser, so you don't need to fire up an external browser". The original is archived; a v2 fork continues it |
| Jellyfin | Port 8096: its docs open it at the machine's LAN address, to set it up | |
| timescope, Tockler | | An Electron window, from the start |

The tools built as a local server with a web UI keep the browser. A window around the
same UI comes later, often from the community, and stays optional: neither ActivityWatch
nor Syncthing rewrote its UI for it.

## What records, and what stops it

| Project | What records | Closing the window | After a crash |
|---|---|---|---|
| ActivityWatch (aw-qt) | Child processes of the tray app: "A service manager and tray icon managing aw-server and watchers" | | The tray app restarts a crashed watcher. Nothing restarts the tray app |
| aw-tauri | The server inside the tray app, the watchers as child processes | | "Exponential backoff restart for crashed modules (up to 3 retries)", then it "stops and notifies the user" |
| timescope | Its single process | "closing the window keeps tracking; *Quit* is in the tray menu" | A watchdog restarts the poll loop inside the app. A crash of the process isn't covered |
| Tockler | Its single process: "every 3 seconds checks the active window" | | |

In each of them the tray app records, or starts the recorders: when it dies, nothing
records until the next logon. A Quit most likely does the same; no page read says so.

This project differs: the poller is its own startup task, apart from the server, the
browser and the tray's menu. Closing the dashboard changes nothing, a crash of the
server doesn't stop the recording, and a crashed poller is relaunched within 5 minutes
by its task (`scripts/install_startup.ps1`). Its tray has Pause and no Quit: the task
would relaunch a poller that quit, and Pause already stops the recording.

## Not found

- timescope: how "Start with Windows" works, and where it installs.
- ActivityWatch: its data folders on Windows (docs.activitywatch.net, "Directories",
  not read), and what the tray's Quit does.
- Ollama: whether it asks before installing an update.
- Plex (its support page refused the fetch) and ManicTime (its docs weren't read).
