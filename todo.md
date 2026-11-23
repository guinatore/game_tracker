# To explore :

- bug: Films & TV (a Store app) is tracked as "Application Frame Host". Store apps' windows belong to ApplicationFrameHost.exe, so every Store app gets that exe's name and no icon (docs/apps.md, "Store apps and AppUserModelID"). Leads: the window AUMID (SHGetPropertyStoreForWindow, already tested in docs/apps.md); the frame window's child `Windows.UI.Core.CoreWindow`, owned by the app's own process. Checked 2026-11-23: the frame belongs to ApplicationFrameHost.exe, its CoreWindow child to SystemSettings.exe; a suspended app's CoreWindow leaves the frame (Films et TV: top-level, cloaked, Video.UI.exe suspended), so only the frame's AUMID always works. The name Task Manager shows matches the package manifest's DisplayName ("Paramètres", "Films et TV"); Video.UI.exe has no FileDescription.
- bug: no window is marked active while a video plays fullscreen in Films & TV. Cause, logged 2026-11-23: in fullscreen the foreground window is still the same ApplicationFrameHost frame, now WS_EX_TOPMOST, but EnumWindows no longer returns it, so get_alt_tab_windows() never sees it. Called directly on that hwnd, is_in_alt_tab() passes. Lead: after EnumWindows, check GetForegroundWindow() itself when it wasn't enumerated. YouTube fullscreen in Chrome is fine. Separate question: watching without input turns idle after 5 min, does a video count as active?
- poller status in the dashboard: show when tracking is paused. The poller and the server only share the DB, so the poller would write its state there (a one-row poller_status table: paused, last poll time, code version), and /api/ongoing or a new /api/status would serve it.
- see failures without opening the logs: with the tray, the deploy step and migrations, there are more ways for the poller to stop. Same status row: a "last poll" older than a minute or two means the poller is not running (crash, MigrationMismatch, killed), and the dashboard shows it in a banner, with the time it was last seen. Later: show the last error from poller.log, and the deployed commit.
- dev DB: a script to copy the prod DB over the dev one. SQLite's backup API on the prod DB opened read-only (a consistent snapshot while the prod poller writes); refuse while a dev poller holds the dev data folder's lock. The copy keeps schema_migration, so the dev poller then runs the branch's own migrations. It is the way out of a MigrationMismatch in dev.
- detect sleep from Windows events instead of poll gaps (WM_POWERBROADCAST: PBT_APMSUSPEND / PBT_APMRESUMEAUTOMATIC, from a hidden-window thread). Low value: the poll-gap check already ends sessions at most one poll late, a lock already counts as background, and gaps are rare (docs/power-states.md).
- rename is_active_window to is_foreground_window: "active" now means foreground with recent input, so an idle session has is_active_window = 1 without being active. A column rename is not additive (older code breaks on the renamed DB): change the backend queries and the frontend types in the same PR.
- automatically get display name from executable. how? From registered start menu entries. From app metadata. From window shortcut.
- app icon detection
- exact time ranges and activity over time: per-app hourly activity table, designed in docs/hourly-activity.md
- activity over time: `anchor` parameter (calendar / start / end) for the buckets. "7 days by week" anchored on the end = one full week ending now, the partial bucket first. Easy for day and week. Months: SQLite normalizes instead of clamping (date('2026-10-31', '-1 month') = 2026-10-01), so compute each edge from the anchor and clamp to the month's end, or keep months on the calendar.
- activity over time: return the bucket CTE from a function (sql, params) and test it against a test DB
- charts: make the number of apps shown before "Other" configurable (maxNamed = 7 in rankEntries, shared by the doughnut and the bars)
- filter on which apps to retrieve: an apps parameter on /api/summary and /api/timeseries, and a picker in the dashboard
- key by game id instead of game name. We need a game registery at some point.
- custom filtering for time period: a from/to date picker next to the period presets. Also, the "today" view gets wiped when going from 11:59pm to midnight.
- app page: the app table, one row per app (icon, name, exe, total time). Edit an app's display name: an override that wins over the exe's name, for the apps it names badly ("Steam Client WebHelper", Geometry Dash has none). Set its tags: game, web, productivity... The server only reads the DB today: editing needs write endpoints, on columns the poller never writes.
- linux compatibility?
- dev tools in the venv: a requirements-dev.txt with black (26.5.1 here, installed by hand) and isort (VS Code's isort.path points to .venv, not installed). Then one formatting commit: at 88, black reformats 5 committed files.
- number of sessions
- custom per-app metadata (easy plugin implementation)
- rewrite with states, but first decide what our states are. just idle and active?

# To do for deployment :

Idea : localhosted webapp ran on a bundled executable. Poller ran on startup, dashboard can be opened from system tray.

- Bundle everything in an exe
- db stored wherever the app is installed.
- Need to automatically setup the application files , startup, tray.
- Provide the installer? the app? The installation is automatic on first startup?

# To understand :

- Record<String, String>
- why don't we reuse the ref in setIntervalconst current = new Date().toDateString()
- refresh: () => Promise<void>
- shallowref
- onScopeDisposes
- onVisibilityChange()
