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
- **In the frontend.** The endpoints keep sending every app. The Dashboard drops the
  rows of the apps not chosen, before ranking the rest into 7 apps and "Other". A tag
  becomes its apps through `/api/apps`, which will list each app's tags.
- **A union.** The filter keeps the chosen apps, and the apps of the chosen tags.
  No exclusion: "every game but this one" becomes the list of the other games (see the
  picker).
- **Not saved**, like the period: a reload shows every app. Saving the filters in the
  URL is in `todo.md`.

## Filtering in the frontend rather than in SQL

SQL was built (#135, closed), and the frontend filter timed on the same responses. The
user sees no difference: a click costs 0.7 µs in the frontend, 6 ms in SQL (12 months by day, 2 apps, through FastAPI, on the
simulated year of `scripts/simulate_year.py`). The frontend version is two `.filter()`
lines, against about 25 lines of SQL and Python. And the picker needs the unfiltered
totals anyway, to sort the apps by their time in the period: filtered in SQL, that is a
second `/summary` request at each refresh.

SQL filtering made the queries faster (12 months by day: 10.2 ms → 2.6 ms) and the
response smaller (168 KB → 31 KB). But the unfiltered view is the default, so it has to
be fast anyway.

Here a filter only drops rows. The backend is needed when a filter changes the
computation (the Timeline merges short visits to other apps into the main app's span),
or when a response gets too large to send whole.

## The picker

One dropdown, the apps grouped by tag, an app listed under each of its tags. Ticking a
tag chooses its apps, and the apps that get the tag later. Ticking an app chooses that
app. The user sees what is included.

- **Unticking an app inside a ticked tag** replaces the tag by the ids of its other apps.
  The choice then no longer includes the apps that get the tag later.
- **Apps with no tag** have a group of their own, made by the frontend: it is not a tag.
- **One series per app**, also when a tag is chosen: to compare the games with each
  other. A series per tag ("games vs work") is a grouping, another feature. The
  endpoints' rows per app allow it: a tag's series is the sum of its apps'.
- **Every app is listed**, sorted by its time in the period, those with none dimmed at
  the end. A chosen app stays listed when the period changes, so it can be unticked.
- Open: **a search box**. Prod has 55 apps, more with an app under several tags.

Before tags exist, the picker is the same dropdown with one group.

## Tags

What they are and how apps get them: `docs/tags.md`.
