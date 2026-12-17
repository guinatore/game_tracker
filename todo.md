# To explore :

- default tags of the apps without a path: remove `__add_default_tags_to_app_without_path` (poller/session_handler.py), a temporary exception to "no code for legacy rows", once the apps #45 created have run again or been tagged by hand. Left: `SELECT count(*) FROM app WHERE exe_path IS NULL` (20 in prod, 2026-12-17).
- bug: Films & TV (a Store app) is tracked as "Application Frame Host". Store apps' windows belong to ApplicationFrameHost.exe, so every Store app gets that exe's name and no icon (docs/apps.md, "Store apps and AppUserModelID"). Leads: the window AUMID (SHGetPropertyStoreForWindow, already tested in docs/apps.md); the frame window's child `Windows.UI.Core.CoreWindow`, owned by the app's own process. Checked 2026-11-23: the frame belongs to ApplicationFrameHost.exe, its CoreWindow child to SystemSettings.exe; a suspended app's CoreWindow leaves the frame (Films et TV: top-level, cloaked, Video.UI.exe suspended), so only the frame's AUMID always works. The name Task Manager shows matches the package manifest's DisplayName ("Paramètres", "Films et TV"); Video.UI.exe has no FileDescription.
- bug: no window is marked active while a video plays fullscreen in Films & TV. Cause, logged 2026-11-23: in fullscreen the foreground window is still the same ApplicationFrameHost frame, now WS_EX_TOPMOST, but EnumWindows no longer returns it, so get_alt_tab_windows() never sees it. Called directly on that hwnd, is_in_alt_tab() passes. Lead: after EnumWindows, check GetForegroundWindow() itself when it wasn't enumerated. YouTube fullscreen in Chrome is fine. Separate question: watching without input turns idle after 5 min, does a video count as active?
- see failures without opening the logs: the sidebar says when no poller runs (poller/tracking.py), not why nor since when. Next: when it was last seen (max(game_session.last_updated_at)?), the last error from poller.log, the deployed commit. Backups: the time of the last start backup, and its last error (a DB failing quick_check).
- pause and resume from the dashboard: the server sets or resets the poller's tracking event (poller/tracking.py); the tray then has to redraw its icon when the event changes.
- restore a backup: stop the poller, then copy a backup over the live DB through SQLite's backup API (like --to-dev: replacing the file would leave the old -wal next to it), then restart. From the CLI first; a dashboard button would need the server to stop the poller.
- monitor the start backup's duration: 0.9–16 s after a boot or a wake (22 of 22, 4–16 Dec 2026), 22–44 ms on a deploy's restart; DB 0.6 MB. Fine as is; look again if a start passes about 30 s or the times grow with the DB. The durations: `Select-String "$env:LOCALAPPDATA\GameTracker\logs\poller.log*" -Pattern '^(\S+ \S+),.*Backed up the DB .*\((\d+) ms\)' | ForEach-Object { '{0}  {1,6} ms' -f $_.Matches[0].Groups[1].Value, $_.Matches[0].Groups[2].Value }`
- detect sleep from Windows events instead of poll gaps (WM_POWERBROADCAST: PBT_APMSUSPEND / PBT_APMRESUMEAUTOMATIC, from a hidden-window thread). Low value: the poll-gap check already ends sessions at most one poll late, a lock already counts as background, and gaps are rare (docs/power-states.md).
- Timeline: make the bucket length a setting (2 minutes now, TIMELINE_BUCKET_MINUTES), or a toggle to the raw intervals; and a toggle to show only the open sessions, only the foreground, or both.
- hour-of-day chart: activity per hour of the day (0 to 23) summed over the period, to see when I usually play. From game_session_foreground_interval, grouped by the time of day only (docs/hourly-activity.md).
- activity over time: `anchor` parameter (calendar / start / end) for the buckets. "7 days by week" anchored on the end = one full week ending now, the partial bucket first. Easy for day and week. Months: SQLite normalizes instead of clamping (date('2026-10-31', '-1 month') = 2026-10-01), so compute each edge from the anchor and clamp to the month's end, or keep months on the calendar.
- activity over time: return the bucket CTE from a function (sql, params) and test it against a test DB
- charts: make the number of apps shown before "Other" configurable (maxNamed = 7 in rankEntries, shared by the doughnut and the bars)
- palettes in light mode: they were made for the dark background, the top app gets a gradient's light end. On the light chart background (#fcfcfb), measured 2026-12-11 (WCAG contrast, 3:1 is the usual minimum for chart marks): only Default holds (lowest 3.0, 1/7 colours under 3:1). Pastel 7/7 under 3:1 (lowest 1.2); Viridis, Plasma, Teal, Blue, Rose 3-4/7 (lowest 1.0-1.2); Rainbow 5/7; Cool, Spring, Sunset, Ocean 3-5/7 (Spring's #ffff00: 1.0, invisible). Lead: in light mode a gradient runs from its dark end and drops its palest stretch; Pastel has no usable version on white (hide it in light mode). The light block of tokens.css had light variants of Default's colours (#2a78d6, #eb6834, #1baf7a, #eda100, #e87ba4, #008300, #4a3aa7, #e34948), removed with the palettes (#60).
- dashboard filters, by app then by tag (set on the Apps page, suggested by the poller): what is decided and what is open in docs/filters.md and docs/tags.md.
- save the dashboard's filters (period, apps, tags) in the URL: a view can be bookmarked, and a reload keeps it.
- tags the user customises: rename them (an `UPDATE tag SET name`: code finds the default tags by `default_key`, so no display name is needed), give each a colour (a new column; the chips share one neutral style for now), create new ones (`default_key` NULL). Names are unique but case-sensitive: decide whether "Game" and "game" may both exist.
- Apps page: each app's total time.
- custom period: a from/to date picker next to the period presets, on the Dashboard. Maybe on the Timeline too, with longer buckets and a time picker, to see a night's sessions. Also, the "today" view gets wiped when going from 11:59pm to midnight.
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
