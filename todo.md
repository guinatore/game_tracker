# To explore :

- poller status in the dashboard: show when tracking is paused. The poller and the server only share the DB, so the poller would write its state there (a one-row poller_status table: paused, last poll time, code version), and /api/ongoing or a new /api/status would serve it.
- see failures without opening the logs: with the tray, the deploy step and migrations, there are more ways for the poller to stop. Same status row: a "last poll" older than a minute or two means the poller is not running (crash, MigrationMismatch, killed), and the dashboard shows it in a banner, with the time it was last seen. Later: show the last error from poller.log, and the deployed commit.
- dev DB: a script to copy the prod DB over the dev one. SQLite's backup API on the prod DB opened read-only (a consistent snapshot while the prod poller writes); refuse while a dev poller holds the dev data folder's lock. The copy keeps schema_migration, so the dev poller then runs the branch's own migrations. It is the way out of a MigrationMismatch in dev.
- migrations: keep them additive (a column with a default, a table, an index), so older code still runs on a newer DB. Renaming or dropping a column, or NOT NULL without a default, breaks it.
- lock screen: check what the poller sees while Windows is locked. Locking does not pause processes, so it is no poll gap. Expected: the app loses the foreground (background), or stays in front with no input (idle after 5 min, once idle detection is in). Test: lock 6 min with a dev poller at debug level.
- detect sleep and lock from Windows events instead of poll gaps: WM_POWERBROADCAST (PBT_APMSUSPEND / PBT_APMRESUMEAUTOMATIC) for sleep, WTSRegisterSessionNotification then WM_WTSSESSION_CHANGE (WTS_SESSION_LOCK / UNLOCK) for lock. Both need a window to receive messages: a hidden-window thread in the poller (the tray's window only exists with --tray). A sleep would call GameSessionRegistry.interrupt() at the exact moment; the poll gap check stays as the backstop for freezes, which send no event.
- poll gaps: after a week of use with poll-gap in prod, read poller.log for "Poll gap" warnings. It decides three things. Gaps on the wall clock only: time.monotonic() skips sleep, so get_unix() (which derives last_updated_at from monotonic) drifts behind the real clock after every sleep, and needs fixing. Gaps of 15-30 s without a sleep: the threshold has false positives, raise it. Many gaps a day: sleep/lock detection from Windows events is worth doing.
- DB writes: every writer must remember to commit (update_session, the registry's session exit). Make the transaction boundary structural instead: one transaction per poll, e.g. `with sessions.poll():` that commits on exit and rolls back on error, with session writes only allowed inside it. Also one commit per poll instead of one per session (about 20 disk syncs every 5 s with 20 open apps): measure before and after.
- rename is_active_window to is_foreground_window: "active" now means foreground with recent input, so an idle session has is_active_window = 1 without being active. A column rename is not additive (older code breaks on the renamed DB): change the backend queries and the frontend types in the same PR.
- migrations: when two PRs both append migration N, the second to merge renumbers its own. Git won't conflict on two appends, and the poller would refuse a DB that ran the other one.
- automatically get display name from executable. how? From registered start menu entries. From app metadata. From window shortcut.
- better name detection
- app icon detection
- make sure time.monotonic() & time.time() used when relevant
- exact time ranges and activity over time: per-app hourly activity table, designed in docs/hourly-activity.md
- activity over time: `anchor` parameter (calendar / start / end) for the buckets. "7 days by week" anchored on the end = one full week ending now, the partial bucket first. Easy for day and week. Months: SQLite normalizes instead of clamping (date('2026-10-31', '-1 month') = 2026-10-01), so compute each edge from the anchor and clamp to the month's end, or keep months on the calendar.
- activity over time: return the bucket CTE from a function (sql, params) and test it against a test DB
- charts: make the number of apps shown before "Other" configurable (maxNamed = 7 in rankEntries, shared by the doughnut and the bars)
- filter on which apps to retrieve: an apps parameter on /api/summary and /api/timeseries, and a picker in the dashboard
- key by game id instead of game name. We need a game registery at some point.
- BUG : 'explorer' detected as running but never appears as foreground.
- make a schema in readme. poller, in-memory- representation with session logic, db, backend, frontend with in memory representation & reconciliation
- instead of constantly polling the DB : poller hooks the API when the user changed focus, the backend sends a SSE.
- set logging to debug
- custom filtering for time period. currently the "today" view gets wiped when going from 11:59pm to midnight.
- tag app : game, web, productivity...
- linux compatibility?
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
