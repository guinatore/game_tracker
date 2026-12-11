# Hourly activity

Status: experiment, started 2026-12-11. Two ways of recording when activity happens
run side by side, each with its own chart on the Experiments page. After a few days of
data, one is kept and the other dropped (see "Dropping one").

Until then, the dashboard counts each session entirely in the range that contains its
`started_at`.

## Problem

A `game_session` row spans the whole time an app is open and holds a single total of
active seconds. Nothing records *when* inside the session that activity happened, so a
session crossing a range boundary cannot be split.

Measured on the dev DB on 2026-10-25: 152 of 650 sessions span more than one calendar
day, holding 49.5 h of the 168.2 h tracked (29%). Example: a chrome session from
2026-10-05 11:57 to 2026-10-06 01:06, 4.7 h active, counts entirely on Oct 5. On the
prod DB on 2026-12-11: 516 of 1,481 sessions (35%) last more than an hour, so an hourly
chart can't be built from sessions either.

## The two models

Both are written by the poller in the poll's transaction, next to the `game_session`
upsert. Both only record time in the foreground: a background app has no rows.

### A: hourly counters (`app_activity_hourly`)

One row per app and per hour, incremented at every poll with the seconds since the
previous one:

```sql
app_activity_hourly (app_id, hour, active_seconds, idle_seconds)  -- PRIMARY KEY (app_id, hour)
```

- `hour`: local "YYYY-MM-DD HH:00:00", like the other timestamps.
- A poll crossing an hour boundary (13:59:58 to 14:00:03) is split: 2 s in one hour,
  3 s in the next.
- Per hour, all apps' active + idle add up to 3600 s at most: a poll interval counts
  for one foreground app only.
- Chart: stacked bars per hour of the day, y axis 0 to 60 min.
- Can't say *when* inside the hour, nor show alt-tabs.

### B: focus intervals (`focus_interval`)

One row per continuous stretch in the foreground, in one state (active or idle):

```sql
focus_interval (id, app_id, started_at, ended_at, is_idle)
```

- The poller opens a row when an app comes to the foreground, or switches between
  active and idle; it moves `ended_at` to the current poll while nothing changes.
- A row ends at the last poll that saw it: another app taking the foreground, the app
  closing, pause and sleep all stop updating it. Nothing is written to close it.
- Same rule as the session counters: a poll interval belongs to the state seen by the
  poll at its end. So an app's interval starts at the poll *before* the one that first
  sees it in the foreground.
- Chart: a Gantt, one lane per app. A faint bar for the time the app was open (its
  sessions, `started_at` to `last_updated_at`), solid bars for the focus intervals,
  paler ones for idle.
- Also gives hourly bars (overlap of the intervals with each hour, in SQL), hour of day,
  and exact ranges: everything A gives, at about one row per minute (measured
  2026-12-11: ~45 focus or idle changes in 50 min of dev log, an upper bound).
- The risk: alt-tabbing cuts the bars into slivers. On a whole day 1 px is ~86 s, so a
  sub-minute cut doesn't show; the chart zooms to the hours with activity.

### Cost

One extra small write per poll each: A upserts one row, B updates one row (inserts one
on a change). The poll already upserts every open session's row.

## The hourly grouping and long periods

"Hour" only makes sense on a single day. The dashboard's "Activity over time" keeps its
day/week/month buckets for now. When the kept model moves there, "Hour" is offered for
Today and Yesterday only; the backend's `MAX_BUCKETS = 1000` already refuses 12 months
by hour (8,760 buckets).

## Dropping one

Both tables come from migrations (10: A, 11: B). Each experiment is its own commit,
tagged in the code with `EXPERIMENT A` or `EXPERIMENT B`.

- Before any deploy: dropping one is dropping its commit.
- After a deploy: the DB has run both migrations, and `migrate()` refuses a DB that ran
  a migration the code doesn't have (`MigrationMismatch`). So the migration stays in
  `MIGRATIONS`, and a new one drops the table (`DROP TABLE app_activity_hourly`). The
  rest of the commit (poller, endpoint, chart) is removed.

## After the experiment

- History before the switch: the table starts empty. Either fall back to counting
  sessions by `started_at` for older ranges, or backfill once (each old session's
  active time in the hour it started, approximate).
- `/api/summary` and `/api/timeseries` read the kept table, so ranges are exact.
- Daylight saving: local hour keys merge the repeated hour when clocks go back. Sums
  stay correct; a Gantt bar crossing the change is off by an hour.

## What the session table is still for

| Question | Sessions | A: hourly | B: intervals |
|---|---|---|---|
| Open right now, and since when (`/api/ongoing`) | yes | no | no |
| How long an app stayed open in one sitting | yes | no | no |
| Number of launches, longest sitting | yes | no | no |
| Activity in an arbitrary range | by start only | to the hour | exact |
| When during the day, alt-tabs | no | per hour | yes |
