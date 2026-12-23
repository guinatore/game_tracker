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
  rows of the apps not chosen, before ranking the rest into named apps and "Other"
  (`docs/charts.md`). A tag becomes its apps through `/api/tag-groups`: each tag lists
  its `app_ids`.
- **A list of apps.** The filter keeps the chosen apps. A tag only ticks or unticks its
  apps: an app that gets the tag later isn't chosen. "Every game but this one" is the
  tag ticked, then that game unticked.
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

One dropdown, the apps grouped by their tag in one group: the Dashboard's grouping, else
the default one (Category), or another picked in a dropdown at the top of the list.
Ticking a tag ticks all its apps, unticking it unticks them all. A tag is ticked when
all its apps are. The user sees what is included. "No grouping" in that dropdown lists
the apps alone, under one "All apps" section, with a checkbox that ticks or unticks them
all.

- **Apps with no tag** in the group have a section of their own, made by the frontend: it
  is not a tag, but its checkbox works the same.
- **One series per app**, also when a tag is chosen: to compare the games with each
  other. A series per tag is the next section.
- **The button shows what is ticked.** A tag of the list's group (above) shows as one
  chip when all its apps are ticked. Each other ticked app shows with its icon and name.
  Picking another group in the list keeps the same apps ticked: only the chips change
  (2026-12-20).
- **× beside the button** unticks every app, without opening the list.
- **Every app is listed**, sorted by its time in the period, those with none dimmed at
  the end. A chosen app stays listed when the period changes, so it can be unticked.
- Open: **a search box**. Prod has 55 apps.

## Per app or per tag group

Decided on 2026-12-18, to compare the time of groups of apps ("games vs social") over a
period; per tag group since 2026-12-21 (`docs/tag-groups.md`). A control beside the
picker, "No grouping" by default, × to go back to it: per group, the doughnut and
Activity over time show one series per tag of the group, plus "No tag", after the
filter. Top apps stays per app.

- **An app has at most one tag per group**, so the series add up to the total, as a
  doughnut needs.
- **In the frontend**, like the filter: the rows are per app, and a tag's time is the sum
  of its apps'. The Dashboard reads `/api/tag-groups` with `/summary`, in parallel: its
  query takes 0.045 ms on a prod copy, against 0.033 ms for the `/api/tags` it replaces
  (2026-12-20). Summing a year by day (61 apps, 365 buckets) per tag takes 0.08 ms
  (Node, 2026-12-18).
- **Colours**: the palette, ranked, as per app. The tag colours are for the chips: they
  are tuned for text, and two prod tags share one (social and media, orange).

## Tags

What they are and how apps get them: `docs/tags.md`.
