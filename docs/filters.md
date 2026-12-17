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

Decided:

- **An app can have several tags.**
- **The poller suggests, then never touches.** When it first resolves an app, the poller
  gives it the tags its rules suggest. After that the tags are the user's: a removed tag
  stays removed.
- **A fixed set of tags for now**, no tag created by the user, but the door stays open.
- **Two tables**: `tag (id, name, default_key)` and `app_tag (app_id, tag_id)`, the
  pair as primary key, both ids declared as references. Not a JSON array on `app`: renaming a tag is
  one row, and `scripts/migration_diff.py` counts the `app_tag` rows pointing to no app
  or tag (SQLite doesn't enforce references here: `foreign_keys` is off). An id inside
  JSON can't be checked that way.
- **Backups**: the previous start backup is kept too (its own MR): tag edits are the
  server's first write that deletes rows.

The first set, from prod's 55 apps (2026-12-16):

| Tag | Prod apps | Suggested by |
|---|---|---|
| game | Geometry Dash, Dark Souls, Rain World, Hollow Knight, Celeste, League of Legends, Fortnite, osu! | an exe under `steamapps\common` |
| launcher | Steam, Riot Client, League's client, Epic, Minecraft Launcher | the user |
| browser | Chrome, Firefox | the user |
| social | Discord | the user |
| media | Windows Media Player, Films & TV; streaming services elsewhere | the user |
| dev | VS Code, Windows Terminal, WinDbg | the user |
| office | LibreOffice, Notepad, Photos, Snipping Tool | the user |
| system | Explorer, Task Manager, the volume mixer, Settings, installers | an exe under `<drive>:\Windows` |

- **launcher** keeps "game" to the time spent playing: League's client alone is 6.7 h.
- The rules are general criteria, not a list of exe names (the hand-written name mapping
  was removed in #52). Store apps can't be told apart yet (they are all
  ApplicationFrameHost, `todo.md`).
- The poller sets `app.store` to 'steam' only for an exe under `steamapps\common`
  (`poller/store/steam.py`), so the path is enough, and it is known when the app is
  added. Rain World, Celeste and TheGame have no store in prod yet: an app's store is
  read when it runs, and they haven't run since the Steam lookup shipped.
- 20 prod apps have no exe path (2026-12-17): #45 created them from old session names,
  and none has run since 22 Nov. The path rules can't suggest their tags until the
  poller sees their path, which it then does once: a temporary exception to "no code
  for legacy rows", removed by its `todo.md` item.

### How the default tags reach the table and the apps

- **A migration inserts them.** Every DB gets the same set at its next start, and a new
  default tag later is a new migration.
- **Code names a default tag by `default_key`** ('game'), never by its name or its id. A
  person may rename a tag, and the ids differ between machines once people create tags:
  a default tag added later gets whatever id is free. A tag a person creates has no key.
- **No id in the code.** The existing apps get their tags from a migration that joins
  `tag` on `default_key` (14 apps in prod: 7 games, 7 system tools). A new app's keys
  come from its exe path (`AppResolver.default_tag_keys`: Steam's `GAME_PATH`, Windows'
  `SystemRoot`), and SQL finds each key's tag when the poller adds the app. Both are in
  #141, so no app added between two deploys misses both. `INSERT ... ON CONFLICT DO
  NOTHING RETURNING id` returns a row only for an app the DB didn't have, so the poller
  never touches a known app's tags, but for the apps without a path (above): no flag is
  needed.
- Open: a person's tag and a later default tag with the same name. `name` is unique, so
  that migration has to either give the key to the person's tag or rename one of them.
