# Dashboard filters: apps and tags

Written on 2026-12-16, before the code. What is decided, and what stays open until
the frontend and the tags are built.

## What it's for

See how much time went to one app, or a few: "how long did I play this game or that
one". The charts name 7 apps and sum the rest into "Other", so an app outside the top 7
can't be seen today. Later, the same for a group of apps: the games, the browsers.

## Decided

- **Where**: the Dashboard (top apps, the doughnut, Activity over time). Not Live, not
  the Timeline: no use case.
- **In SQL.** `/summary` and `/timeseries` take a repeated `app_id`
  (`?app_id=3&app_id=7`). One clause, `get_app_filter_clause()` in
  `backend/api/helpers.py`, filters both. Tags will add a `tag_id` to the same clause.
- **A union.** The filter keeps the chosen apps, and later the apps of the chosen tags.
  No exclusion: "every game but this one" can't be expressed.
- **Not saved**, like the period: a reload shows every app. Saving the filters in the
  URL is in `todo.md`.

## Filtering in SQL or in the frontend

The frontend already receives every app, so it could filter the rows itself: two
`.filter()` lines, one in `DashboardView`, one in `ActivityOverTime`. SQL was chosen
anyway: the computation stays in SQL like the rest of the API, and a tag filter is one
more condition in the same clause. Both are fast enough.

Measured on the simulated year (`scripts/simulate_year.py`: 55 apps, 7,300 sessions,
219,000 foreground intervals), median of 15 runs, in ms, `/summary` | `/timeseries`:

| Range | Every app | 1 app | 2 apps | 1 rarely used app |
|---|---|---|---|---|
| Today, by hour | 0.3 \| 1.3 | 0.3 \| 1.3 | 0.3 \| 1.3 | 0.3 \| 1.3 |
| 30 days, by day | 0.5 \| 1.1 | 0.4 \| 0.5 | 0.4 \| 0.6 | 0.3 \| 0.5 |
| 12 months, by month | 2.3 \| 4.2 | 1.3 \| 1.7 | 1.5 \| 2.0 | 0.9 \| 1.0 |
| 12 months, by day | 2.2 \| 10.2 | 1.3 \| 2.6 | 1.5 \| 3.1 | 0.9 \| 1.7 |

A filtered query is never slower, so no index on `game_session (app_id)`.

What a click costs, 12 months by day, 2 apps chosen:

| | Click | Response |
|---|---|---|
| SQL: a refetch through FastAPI | 6 ms (`/timeseries`), 3 ms (`/summary`), in parallel | 31 KB instead of 168 KB |
| Frontend: filter the rows already there | 0.7 µs | 168 KB, every 30 s too |

The chart redraws the same either way.

## The picker: open

The idea so far: one dropdown, the apps grouped by tag, an app listed under each of its
tags. Ticking a tag sends its `tag_id`: it includes the tag's apps, and the apps that
get the tag later. Ticking an app sends its `app_id`. The user sees what is included.

Open points:

- **Unticking an app inside a ticked tag.** A union can't say "this tag but not this
  app". Either the tag's apps show as included and can't be unticked, or unticking one
  replaces the tag by its other apps (and loses the apps tagged later), or the filter
  learns exclusions (`and app_id not in (...)`).
- **Apps with no tag** need a group of their own, which is not a tag.
- **Only the apps on screen.** The picker could list only the apps with time in the
  period: a shorter list, and no choice that gives empty charts. But the list then
  moves when the period changes, a chosen app with no time in the new period must stay
  listed (or it can't be unticked), and the picker needs the unfiltered `/summary`
  while the charts get the filtered one. A middle way: every app, sorted by time in the
  period, those with none dimmed at the end.
- **One series per app or per tag** when a tag is chosen. Per app is what the filter is
  for. Per tag ("games vs work") is a grouping, another feature.
- **A search box**: prod has 55 apps, more with an app under several tags.

Whatever the picker looks like: the chosen ids live in `useFilters`, next to the
period, the fetches send them, and the charts refetch when they change. Before tags
exist, the picker is the same dropdown with one group.

## Tags: open, before the migration

Decided:

- **An app can have several tags.**
- **The poller suggests, then never touches.** When it first resolves an app, the poller
  gives it the tags its rules suggest. After that the tags are the user's: a removed tag
  stays removed.
- **A fixed set of tags for now**, no tag created by the user. A `tag` table (id, name)
  rather than a list in a `CHECK`, so creating tags later is a route, not a migration.

Open:

- **The tags.** Candidates: game, browser, social, streaming, dev, system (Explorer,
  Task Manager).
- **The rules.** General criteria, not a list of exe names (the hand-written name
  mapping was removed in #52): from a store (Steam) → game; exe under `C:\Windows` →
  system. Streaming services have no obvious criterion, and Store apps can't be told
  apart yet (they are all ApplicationFrameHost, `todo.md`).
- **The apps that exist when the tags ship**: the same rules, run once by the migration.
- **Backups**: tag edits are the server's second write. `todo.md` says to keep the
  previous start backup too, or to back up before each edit.
