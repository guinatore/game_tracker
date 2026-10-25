# Per-app hourly activity table

Status: designed, not implemented (deferred on 2026-10-25). Until then, the time filter
counts each session entirely in the range that contains its `started_at`.

## Problem

A `game_session` row spans the whole time an app is open and holds a single total of
active seconds. Nothing records *when* inside the session that activity happened, so a
session crossing a range boundary cannot be split.

Measured on the dev DB on 2026-10-25: 152 of 650 sessions span more than one calendar
day, holding 49.5 h of the 168.2 h tracked (29%). Example: a chrome session from
2026-10-05 11:57 to 2026-10-06 01:06, 4.7 h active, counts entirely on Oct 5.

Exact ranges (Today / Yesterday around midnight) and the "Activity over time" chart
both need activity bucketed by time.

## Design

One extra table, only ever incremented:

```sql
CREATE TABLE IF NOT EXISTS app_activity_hourly (
    name TEXT NOT NULL,
    hour TEXT NOT NULL,              -- local "YYYY-MM-DD HH:00:00", like the other timestamps
    active_seconds REAL NOT NULL,
    PRIMARY KEY (name, hour)
);
```

**Write.** `GameSession.update` (poller/session_handler.py) already computes
`last_polling_interval`, the seconds since the previous poll, and adds it to the session
total when the app is in the foreground. In that same `if is_foreground:` block, add the
interval to the current hour:

```python
cur.execute(
    """
    INSERT INTO app_activity_hourly (name, hour, active_seconds) VALUES (?, ?, ?)
    ON CONFLICT (name, hour) DO UPDATE SET active_seconds = active_seconds + excluded.active_seconds
    """,
    (self.name, current_hour, last_polling_interval),
)
```

The session row is *overwritten* at each poll with a running total; the hourly row is
*incremented* with the delta. A crash loses at most one poll, and nothing needs
reconciling.

**Read.**

```sql
-- /api/summary
SELECT name, SUM(active_seconds) AS duration
FROM app_activity_hourly WHERE hour >= :from AND hour < :to GROUP BY name;

-- /api/timeseries (hourly buckets; group on substr(hour, 1, 10) for days)
SELECT hour, name, SUM(active_seconds) AS duration
FROM app_activity_hourly WHERE hour >= :from AND hour < :to GROUP BY hour, name;
```

The response shape of `/api/summary` does not change, so the frontend needs nothing for
the summary. The over-time chart needs `/api/timeseries` and `TIMESERIES_ENDPOINT_AVAILABLE`
set to true in frontend_vue/src/api/client.ts.

## Details to handle

1. **Polls crossing an hour boundary.** A poll at 13:59:58 then 14:00:03 is 2 s in one
   hour and 3 s in the next. Either attribute it all to the later hour (off by at most one
   polling interval per app per hour, about 0.1%) or split it into two upserts.
2. **Creating the table in existing DBs.** `setup_database()` only runs its DDL when the
   DB file does not exist yet ("Database already exists, skipping setup"). The
   `CREATE TABLE IF NOT EXISTS` must run at every start, or existing DBs never get the table.
3. **History before the switch.** The table starts empty. Either fall back to counting
   sessions by `started_at` for ranges before the deployment date, or backfill once by
   putting each old session's active time in the hour it started (approximate, same
   limitation as today).
4. **Large gaps between polls.** If the PC sleeps while an app is in the foreground, the
   next `last_polling_interval` may be hours, all landing in one bucket. The session table
   already has this issue. Not yet checked: whether `time.monotonic()` advances during sleep
   on Windows. Capping one increment at about twice `POLLING_INTERVAL_SECONDS` is cheap
   protection either way.
5. **Daylight saving.** Local hour keys merge the repeated hour when clocks go back: two real
   hours share one row. Sums stay correct.

## What the session table is still for

The hourly table does not replace `game_session`:

| Question | Session table | Hourly table |
|---|---|---|
| Which apps are open right now, and since when (live tab, `/api/ongoing`) | yes | no: only foreground time is recorded, a background app has no rows |
| How long an app stayed open, in one sitting | yes (`started_at` to `last_updated_at`) | no: session boundaries are lost |
| Number of launches, longest sitting | yes | no |
| Idle time | per session | could be added per hour |
| Activity in an arbitrary time range | approximate (by start) | exact to the hour |
| Activity over time (chart) | no | yes |

**Option for later:** key the hourly rows by session too, `(name, session_started_at, hour)`.
Durations would then live only in the hourly table (a session total is the sum of its
hours), and `game_session` would shrink to an open/close record with no counter
overwritten at every poll.

## Implementation checklist

- [ ] `CREATE TABLE IF NOT EXISTS app_activity_hourly` at every poller start
- [ ] Upsert in `GameSession.update`, with the boundary rule and the gap cap
- [ ] Decide: fallback to sessions or one-off backfill for older data
- [ ] `/api/summary` reads the hourly table
- [ ] `/api/timeseries`, then `TIMESERIES_ENDPOINT_AVAILABLE = true`
- [ ] Tests: hour-boundary poll, sleep gap, an existing DB gets the table, summary vs hand-written SQL
