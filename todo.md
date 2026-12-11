# To explore :

- bug: Films & TV (a Store app) is tracked as "Application Frame Host". Store apps' windows belong to ApplicationFrameHost.exe, so every Store app gets that exe's name and no icon (docs/apps.md, "Store apps and AppUserModelID"). Leads: the window AUMID (SHGetPropertyStoreForWindow, already tested in docs/apps.md); the frame window's child `Windows.UI.Core.CoreWindow`, owned by the app's own process. Checked 2026-11-23: the frame belongs to ApplicationFrameHost.exe, its CoreWindow child to SystemSettings.exe; a suspended app's CoreWindow leaves the frame (Films et TV: top-level, cloaked, Video.UI.exe suspended), so only the frame's AUMID always works. The name Task Manager shows matches the package manifest's DisplayName ("Paramètres", "Films et TV"); Video.UI.exe has no FileDescription.
- bug: no app is in the foreground while one of its owned windows is: dialogs, WMP fullscreen. Owned windows fail is_in_alt_tab() (Alt+Tab shows them under their owner's entry), and get_alt_tab_windows() compares the foreground hwnd with the Alt+Tab windows' own hwnds. Logged 2026-11-25, the foreground window and its GetAncestor(GA_ROOTOWNER):
  - Chrome "Enregistrer sous" (`#32770`): owned by the Chrome window, the root owner, in Alt+Tab.
  - Explorer "Confirmation du remplacement" (`#32770`): owned by the `CabinetWClass` window, in Alt+Tab.
  - WMP fullscreen: `CWmpControlCntr` (tool window) owned by `WMPTransition` (tool window) owned by `WMP Skin Host`, in Alt+Tab: a 2-level chain, so GW_OWNER isn't enough. WMP's other owned `WMP Skin Host` windows too.
  - Taskbar (`Shell_TrayWnd`), Alt+Tab switcher, Start search: their own root owner, not in Alt+Tab, stay without a foreground app.
  Fix: `is_foreground = hwnd in (foreground_hwnd, GetAncestor(foreground_hwnd, GA_ROOTOWNER))`, ~3 lines. Keep matching the window itself: older WinForms/Delphi apps own their forms with a hidden window (from memory). Not by process: the taskbar and desktop would count as explorer. Changes the history: dialog time is background until then, active after.
- watching a video without input turns idle after 5 min: does a video count as active?
- bug: the resolver misses the name of exes that declare their strings in one language and store them in another. Notepad and Snipping Tool declare language 0000 but store their strings under 0409 (US English): name() reads nothing, and they show their file name. Checked 2026-12-12: win32api reads ProductName from \StringFileInfo\040904b0 ("Notepad", "Snipping Tool"), and .NET's FileVersionInfo finds it too. Their FileDescription is the file name ("Notepad.exe"): skip a description that is just the file name. The other nameless everyday exes have no name to read: no version resource (Geometry Dash, Photos, You Have to Win the Game), or a version with no names (Rain World, Hollow Knight).
- app.name as the only source of names: then remove get_session_name_join (backend/api.py) and the session-name fallback of get_app_name_column. On 2026-12-12, 28 of 55 apps had no app.name, and every endpoint showed their session name (the exe file name) instead. Steps: the poller stores the exe file name on app.name when the resolver finds none (quick); the resolver bug above; the display name override of the app page (below).
- poller status in the dashboard: show when tracking is paused. The poller and the server only share the DB, so the poller would write its state there (a one-row poller_status table: paused, last poll time, code version), and /api/ongoing or a new /api/status would serve it.
- see failures without opening the logs: with the tray, the deploy step and migrations, there are more ways for the poller to stop. Same status row: a "last poll" older than a minute or two means the poller is not running (crash, MigrationMismatch, killed), and the dashboard shows it in a banner, with the time it was last seen. Later: show the last error from poller.log, and the deployed commit. Same row for backups: the time of the last start backup, and its last error (a DB failing quick_check), shown in the banner.
- restore a backup: stop the poller, then copy a backup over the live DB through SQLite's backup API (like --to-dev: replacing the file would leave the old -wal next to it), then restart. From the CLI first; a dashboard button would need the server to stop the poller.
- backups only catch a corrupted file: quick_check passes on wrong data (a bug deleting rows, a bad migration). Nothing deletes rows today; the writers are the migrations (covered by the 10 deploy backups), hand-run SQL (run `python -m database.snapshot` first) and the poller's upsert of open sessions. The start slot is replaced at the next start. The risk rises with the app page's write endpoints: then keep the previous start backup too, or back up before each edit.
- detect sleep from Windows events instead of poll gaps (WM_POWERBROADCAST: PBT_APMSUSPEND / PBT_APMRESUMEAUTOMATIC, from a hidden-window thread). Low value: the poll-gap check already ends sessions at most one poll late, a lock already counts as background, and gaps are rare (docs/power-states.md).
- automatically get display name from executable. how? From registered start menu entries. From app metadata. From window shortcut.
- app icon detection
- Timeline: make the bucket length a setting (2 minutes now, TIMELINE_BUCKET_MINUTES), or a toggle to the raw intervals; and a toggle to show only the open sessions, only the foreground, or both.
- hour-of-day chart: activity per hour of the day (0 to 23) summed over the period, to see when I usually play. From game_session_foreground_interval, grouped by the time of day only (docs/hourly-activity.md).
- activity over time: `anchor` parameter (calendar / start / end) for the buckets. "7 days by week" anchored on the end = one full week ending now, the partial bucket first. Easy for day and week. Months: SQLite normalizes instead of clamping (date('2026-10-31', '-1 month') = 2026-10-01), so compute each edge from the anchor and clamp to the month's end, or keep months on the calendar.
- activity over time: return the bucket CTE from a function (sql, params) and test it against a test DB
- charts: make the number of apps shown before "Other" configurable (maxNamed = 7 in rankEntries, shared by the doughnut and the bars)
- palettes in light mode: they were made for the dark background, the top app gets a gradient's light end. On the light chart background (#fcfcfb), measured 2026-12-11 (WCAG contrast, 3:1 is the usual minimum for chart marks): only Default holds (lowest 3.0, 1/7 colours under 3:1). Pastel 7/7 under 3:1 (lowest 1.2); Viridis, Plasma, Teal, Blue, Rose 3-4/7 (lowest 1.0-1.2); Rainbow 5/7; Cool, Spring, Sunset, Ocean 3-5/7 (Spring's #ffff00: 1.0, invisible). Lead: in light mode a gradient runs from its dark end and drops its palest stretch; Pastel has no usable version on white (hide it in light mode). The light block of tokens.css had light variants of Default's colours (#2a78d6, #eb6834, #1baf7a, #eda100, #e87ba4, #008300, #4a3aa7, #e34948), removed with the palettes (#60).
- filter on which apps to retrieve: an apps parameter on /api/summary and /api/timeseries, and a picker in the dashboard. With it, maybe an index on game_session (app_id), to measure then. The session-name join (get_session_name_join) doesn't need one: 0.9 ms without, 0.8 ms with, on a simulated year (2026-12-12).
- key by game id instead of game name. We need a game registery at some point. game_session's primary key is still (name, started_at), while the code keys sessions by app_id since the renames: make it (app_id, started_at), which also serves the per-app reads. name then only remains as the fallback display name, when the exe has none.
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
