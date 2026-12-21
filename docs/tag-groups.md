# Splitting the apps: tags, tag groups and the other options

Discussed on 2026-12-20, after trying a "Per tag" view of the Dashboard, by tag set
(option 1, not merged). **Decided the same day: tag groups (option 4).** What is built:
"Decided" below.

## The problem

Tags do two jobs, and they want different things.

- **Filtering** wants many tags per app. Tick "game", untick one game: any mix of tags
  works, and an app under several tags is fine. The picker does this well today.
- **Charts** want a partition: every app in exactly one group, so that the groups add
  up to the total. A doughnut's shares must add up to 100%.

With several tags per app, a per-tag chart splits the apps by tag set ("game +
launcher"). That is a partition, but it doesn't scale: with 5 or 6 tags per app there
are dozens of sets, and no one wants to read them.

And "type of app" (game, dev, browser…) is only one way to split the apps. Others:
favourite or not, with a time limit or not, productive or not. A single list of tags
mixes them all.

The maintainer's use case: **productive time vs game time, per day.**

## The options

1. **Several tags per app, the chart per tag set.** Tried, not merged (2026-12-18).
   The filter is easy. The chart is right, but unreadable with many tags per app.
2. **At most one tag per app.** `app.tag_id`, no `app_tag` table: much less code. But
   one way to split only: "favourite" has nowhere to go next to "game".
3. **A tag tree.** Each tag can have sub-tags, and each app is in one leaf tag. The
   chart picks how deep to unfold: "productivity", or "dev" vs "browser" inside it.
   This answers "productive vs game" directly. But it is still one way to split.
4. **Tag groups.** A tag group is one way to split the apps, and its tags are the
   parts: "Category" (game, dev, browser…), "Favourite" (yes), "Purpose" (productive,
   leisure). An app has **at most one tag per group**, so it can have no tag, or
   several from different groups. The chart picks a group: its tags, plus "No tag",
   are a partition. The filter keeps any mix of tags, across groups.
5. **Custom fields on apps, as Notion's databases have**: boolean, number, category,
   multi-select. The most flexible.

| | Charts | Filter | Several ways to split | Model |
|---|---|---|---|---|
| 1. tag sets | right, unreadable with many tags | easy | mixed in one list | `app_tag` |
| 2. one tag | simple | easy | no | `app.tag_id` |
| 3. tree | simple, picks a level | easy | no | `tag.parent_id` |
| 4. tag groups | simple, picks a group | easy | yes | `tag_group`, `app_tag` |
| 5. fields | depends on the field's type | per type | yes | a table per value type, or JSON |

## Thoughts (2026-12-20)

- **Option 4 covers option 5's category and boolean fields; number and multi-select
  fields need more work.** A category field is a tag group, and a boolean is a group
  with one tag ("Favourite", or no tag). A multi-select puts an app in several parts,
  the tag sets of option 1: each of its choices would be a one-tag group ("co-op",
  "with friends"). A number, such as a time limit, needs ranges before it splits the
  apps: it is rather a setting read by another feature (a limit, a goal).
- **Option 4 contains option 2 and the main tag.** One group is option 2. When the
  chart picks a group, the app's tag in that group is its main tag for that chart.
- **Option 3 can come later, inside option 4**: a parent for each tag, inside its
  group. Until then, "productive vs game" is a second group ("Purpose") next to
  "Category". The cost: nothing makes the two agree, so an app can be "dev" and
  "leisure". A tree is worth it only if two levels are needed often.
- **A model sketch**: `tag_group (id, name, default_key)`, `tag.tag_group_id`, and
  `app_tag (app_id, tag_group_id, tag_id)` with the primary key
  `(app_id, tag_group_id)`. The DB itself then refuses two tags of one group.
  `app_tag.tag_group_id` repeats the tag's group so that the key can hold it. A
  reference from `(tag_group_id, tag_id)` to `tag (tag_group_id, id)` says the two
  agree. `foreign_keys` is off, so `scripts/migration_diff.py` would check it.
- **The migration**: the 8 default tags become a "Category" group. In prod no app has two
  tags (2026-12-18), so nothing is lost. Another user's app with two default tags
  needs a rule in the migration (which one stays), and a note to the users.
- **A limit of every option**: tags describe apps, not time. A browser is work in the
  morning and videos at night, and no tag on Chrome tells the two apart. That needs
  the window title, or rules by time of day: another feature.

## Decided

On 2026-12-20: tag groups, option 4.

- **A tag belongs to one group**, and an app has at most one tag per group. The 8
  default tags make the default group "Category" (`tag_group.default_key =
  'category'`).
- **A tag's name is unique inside its group**, case ignored: "Favourite: yes" and
  "Time limit: yes" can both exist. A group's name is unique, case ignored.
- **The DB refuses two tags of one group on an app**: `app_tag`'s primary key is
  `(app_id, tag_group_id)`. Setting an app's tag in a group replaces the one it had.
- **An app with two tags of one group** when the migration runs keeps the tag with
  the lowest id, the oldest one: the default tags come first. Prod has no such app
  (2026-12-18).
- **The Dashboard per group**: the grouping control lists "No grouping" and each
  group. Grouped by Category, an app's time counts under its Category tag, or under
  "No tag".
- **The picker shows one group at a time** (2026-12-21), picked in a dropdown at the
  top of its list: the Dashboard's grouping, else Category, or "No grouping". The
  label shows the chips of that group, then the other ticked apps.

## Cost

Measured on 2026-12-20. No chart query reads the tag tables: `/summary`,
`/timeseries` and `/timeline` sum per app, and the Dashboard groups in the browser. The
tag tables are read by `/api/tags`, `/api/apps` (each app's `tag_ids`), the tag routes,
and the poller once per new app, never at each poll.

The `/tags` query with one more join, on `tag_group`, 2000 runs each:

| Data | Query | Time |
|---|---|---|
| prod copy: 8 tags, 44 `app_tag` rows | today's | 0.015 ms |
| same | with `tag_group` | 0.016 ms |
| made up: 500 apps, 10 groups of 8 tags, 5000 `app_tag` rows | with `tag_group` | 0.84 ms |

The risk is the number of rows drawn. The picker shows one group at a time, so each
app once. The Apps page has a cell per app and group, each with its tag popover, drawn
even when closed. From the last API response to the rows painted, in headless Edge,
median of 7 loads (2026-12-21), the made-up groups with a tag on every app:

| Data | Rows | Painted |
|---|---|---|
| prod copy, 65 apps, before tag groups | 109 | 74 ms |
| same, 2 groups | 111 | 73 ms |
| 500 apps, before tag groups | 545 | 176 ms |
| 500 apps, 2 groups | 546 | 223 ms |
| 500 apps, 10 groups of 8 tags | 546 | 608 ms |

At prod's size, the groups cost nothing visible. With many apps and groups, the
popovers' content could be drawn only when opened.

## Other use cases

What people could do with apps split into groups, beyond the charts:

- **Limits and goals**: at most 2 h of games a day, at least 1 h of dev. A progress bar
  on the Dashboard; later a tray warning from the poller (that has a cost).
- **Streaks**: the days in a row with a goal met, or with no game before 18:00.
- **Comparing periods**: this week against last week, per group.
- **When**: the hours of the day each group takes, over a period ("hour-of-day chart"
  in `todo.md`, per group).
- **Hiding the noise**: a "Hidden" group (Explorer, Task Manager, installers) that the
  charts leave out by default.
- **Saved views**: a named filter and split ("Work": the productive apps, per Category),
  with the filters in the URL (`todo.md`).
- **Groups that fill themselves**: the store (Steam, Epic), from what the poller
  already reads (`app.store`). The poller's default tags are this idea already.
- **Favourites**: pinned on the Live page, or always named in the charts instead of
  folded into "Other".
