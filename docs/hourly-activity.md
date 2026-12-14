# Hourly activity

Status: decided and built on 2026-12-12, after an experiment on 2026-12-11. The poller
records foreground intervals (`game_session_foreground_interval`): when each app was in the foreground. Activity
over time reads them for its Hour grouping, the Timeline page for its lanes. Everything else
still counts sessions on their start day.

## Problem

A `game_session` row spans the whole time an app is open and holds a single total of
active seconds. Nothing records *when* inside the session that activity happened, so a
session crossing a range boundary cannot be split, and an hourly chart can't be drawn.

Measured on the dev DB on 2026-10-25: 152 of 650 sessions span more than one calendar
day, holding 49.5 h of the 168.2 h tracked (29%). On the prod DB on 2026-12-11: 516 of
1,481 sessions (35%) last more than an hour.

## The experiment

Two models ran side by side on the dev instance on 2026-12-11, each in its own commit,
each with charts on an Experiments page. That code isn't kept: this section and its
screenshots are the record. The screenshots were taken again on 2026-12-13, from the same
day's data, in the Viridis palette and with today's names; the experiment's charts were
rebuilt for that, from the intervals the poller recorded (the backfill came after).

- **A, hourly counters**: one row per app and per hour, `(app_id, hour, active_seconds,
  idle_seconds)`, incremented at every poll, a poll crossing an hour split in two.
- **B, foreground intervals**: one row per continuous stretch in the foreground, active or
  idle, `(app_id, started_at, ended_at, is_idle)`.

And two charts computed from B's table, with no table of their own:

- **C, top app per 5-minute bucket**: B's timeline with the day cut into 5-minute buckets,
  each given to the app most in the foreground during it.
- **D, hourly bars**: A's chart, from B's intervals instead of A's counters.

The hourly bars, from B's intervals (D). From A's counters they were the same: within
1 s for every app and hour, 18:00 to 21:59 (17:00 differs by 158 s: A's migration ran
3 minutes before B's).

![Hourly bars on 2026-12-11](images/hourly-activity/experiment-hourly-bars.png)

B's timeline, raw: every alt-tab cuts the bars into slivers.

![Raw foreground intervals on 2026-12-11](images/hourly-activity/experiment-timeline-raw.png)

C, the same day in 5-minute buckets: readable, a shorter visit to another app can be
absorbed by the bucket's top app.

![The same timeline in 5-minute buckets](images/hourly-activity/experiment-timeline-5-min.png)

### A against B

| | A: hourly counters | B: foreground intervals |
|---|---|---|
| Hourly bars | yes | yes, computed: same numbers as A, within 1 s |
| Timeline, order of the apps, alt-tabs | no: doesn't know when inside the hour | yes |
| Exact ranges | to the hour | to the poll |
| Size | small, bounded: one row per app and hour | grows with every switch |
| Long reads (a year) | a few ms | ~0.1 s |
| Writes | 1 upsert per poll | 1 update per poll, 1 insert per change |
| Code | splits a poll at hour boundaries | no split; overlap sums in SQL at read time |

B answers every question A does, and A can't be turned back into B: hours lose the
order. The heaviest part of B is not the poller (45 lines against A's 34) but the reads
(80 lines against 50): every query measures intervals against time buckets.

What B costs more, on a throwaway DB filled with a year of data (4 apps an hour for A;
for B, a change every minute for 10 h a day):

| | A | B |
|---|---|---|
| Rows a year | 14,600 (0.91 MB) | 219,000 (20.08 MB) |
| One day, per app | 0.4 ms | 0.6 ms |
| One year, per app | 2.1 ms | 98.2 ms |
| One year, by month | 4.4 ms | 122.1 ms |

The bound is close to real use: the dev DB recorded 57 intervals per hour in the
foreground (400 in 7.0 h). For scale, the prod DB was 0.94 MB in total. Both experiments
together added 0.02 ms per poll.

## The decisions

- **B is kept**, A dropped before any deploy, so its migration went with it.
- **Each interval names its session**: `app_id` and `session_started_at` are
  game_session's `(app_id, started_at)`. To reconcile the two tables, or count a stretch
  on its session's start day. Unique in practice (no duplicate in prod or dev on
  2026-12-12), and game_session's primary key since migration 15. It survives the renames migrations do to session names,
  which a link on `name` wouldn't.
- **Old sessions are backfilled**, one active interval each (see "Backfill").
- **Session totals stay**: the live cards read them, and launches and sittings need
  sessions anyway.
- **Two charts, two places**: the hourly bars say *when* I spent my time, the timeline *what*
  I did and in what order. The bars go into the dashboard's Activity over time as an Hour
  grouping, for Today and Yesterday; the timeline gets a page of its own.
- **The timeline shows 2-minute buckets**, not the raw intervals: C's readability, with less
  smoothing than 5 minutes. A setting for the length is in the todo.
- **Start day or when it happened**: see below.

### Start day or when it happened

A session counts on the day it started, and that's wanted: the time played after
midnight, before bed, belongs to "yesterday". Counted by when it happened instead, the
numbers move: on a copy of the prod DB, 46 of 70 days by more than a minute, up to 2.7 h.

So each view keeps the attribution it's for:

- **Day, week, month** (Activity over time, and `/summary` behind the top tiles): the
  sessions, by start day. Their numbers don't move, and the bars sum to the tiles.
- **Hour, and the timeline**: the intervals, by when. They exist to show when.

It's also the faster split. A simulated year (6,935 sessions at prod's rate, 208,050
intervals at the measured rate):

| Query | Sessions | Intervals |
|---|---|---|
| Summary, 1 day | 0.2 ms | 0.6 ms |
| Summary, 12 months | 1 ms | 85 ms |
| Timeseries, 12 months by month | 17 ms | 221 ms |
| Timeseries, 12 months by day | 419 ms | 217 ms (5.6 s with an unbounded join) |

## The table

```sql
game_session_foreground_interval (id, app_id, session_started_at, started_at, ended_at, is_idle)
-- index on ended_at
```

- The poller opens a row when an app comes to the foreground, or switches between active
  and idle; it moves `ended_at` to the current poll while nothing changes.
- A row ends at the last poll that saw it: another app taking the foreground, the app
  closing, pause and sleep all stop updating it. Nothing is written to close it.
- Same rule as the session totals: a poll interval belongs to the state seen by the poll
  at its end, and idle is 5 minutes without input (`IDLE_THRESHOLD_SECONDS`). The first
  5 minutes away count as active: the poller only knows afterwards, and doesn't backdate.
- Background time has no rows: an app open behind another one is only in its session.
- Daylight saving: local timestamps repeat an hour when clocks go back. Sums stay
  correct; a bar crossing the change is off by an hour.

### Backfill

Migration 11 gives each session recorded before the table one active interval: from its
start, as long as its active time. Totals per session stay exact (0.5 ms off at most);
when inside the session is a guess, so old days can show overlapping bars, and an hour
past 60 min. Not backfilled: idle time, and sessions with no active time. Sessions that
already have intervals are skipped, so the poller's rows are never doubled. On a copy of
the prod DB: 1,498 intervals in 4 ms.

## Measuring intervals against time

`get_foreground_seconds_per_bucket_statement(bounds)` (backend/api/helpers.py) is the one place that does it:
active and idle seconds per bucket and app for any bucket CTE, plus where the foreground time starts
and ends inside each bucket. Hour buckets and the timeline use it.

Its join is bounded: an interval ends at most `max_length` after it starts, so a bucket
reads only the rows whose `ended_at` is within [bucket start, bucket end + `max_length`),
a short stretch of the index. Unbounded, each bucket read every row ending after it.
One very long interval (an app in front all night, idle) widens the bound for every
bucket; splitting intervals at midnight would cap it, if it ever matters.

## The views

Activity over time, Yesterday by hour: the bars of the experiment's day. 15:00 comes from
backfilled sessions, which overlap.

![Activity over time by hour](images/hourly-activity/activity-over-time-hour.png)

The Timeline page, same day, in 2-minute buckets. Before 17:34, when the poller started
recording, the solid bars are the backfill: one bar per session, from its start.

![The Timeline page](images/hourly-activity/timeline-page.png)

## If the size becomes a problem

20 MB a year is small for SQLite, so nothing is done now. Most rows are alt-tab glimpses
(dev DB, 400 intervals):

| Intervals shorter than | Rows | Time they hold |
|---|---|---|
| 5 s | 32% | 1.1% |
| 10 s | 52% | 3.2% |
| 30 s | 72% | 8.6% |
| 60 s | 82% | 15.6% |

Mitigations, cheapest first:

- Merge short intervals into their neighbours, once old enough (say after 30 days, at the
  poller's start, like the backups). Under 10 s halves the table and moves 3% of the
  time to a neighbouring app; recent days keep their exact timeline.
- Roll up old days: past a year, keep only hourly sums and delete the intervals. Those
  days lose their timeline, not their bars.
- Smaller rows: timestamps as integers instead of 23-character text. A migration that
  rewrites the table, and every query reading it.
- Not chosen: ignoring short switches when writing. It saves the same rows, but the time
  is lost for good, recent days included.

If 12-month views lag, add a daily summary computed from the intervals for finished
days, rather than a second table the poller writes.

## Removing a table after a deploy

`migrate()` refuses a DB that ran a migration the code doesn't have
(`MigrationMismatch`). Once deployed, a table goes with a new migration (`DROP TABLE`),
and its migration stays in `MIGRATIONS`.

## What the session table is still for

| Question | Sessions | Foreground intervals |
|---|---|---|
| Open right now, and since when (`/api/ongoing`) | yes | no |
| How long an app stayed open in one sitting | yes | no |
| Number of launches, longest sitting | yes | no |
| Activity on a day, as I count it (by start) | yes | yes, through the link |
| When during the day, alt-tabs | no | yes |
