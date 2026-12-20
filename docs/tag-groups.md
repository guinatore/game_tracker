# Splitting the apps: tags, tag groups and the other options

Discussed on 2026-12-20, after the Dashboard got its "Per tag" view (`docs/filters.md`,
"Per app or per tag"). **Decided the same day: tag groups (option 4).** What is built
and what stays open: "Decided" and "Open" below.

## The problem

Tags do two jobs, and they want different things.

- **Filtering** wants many tags per app. Tick "game", untick one game: any mix of tags
  works, and an app under several tags is fine. The picker does this well today.
- **Charts** want a partition: every app in exactly one group, so that the groups add
  up to the total. A doughnut's shares must add up to 100%.

With several tags per app, the per-tag view splits the apps by tag set ("game +
launcher"). That is a partition, but it doesn't scale: with 5 or 6 tags per app there
are dozens of sets, and no one wants to read them.

And "type of app" (game, dev, browser…) is only one way to split the apps. Others:
favourite or not, with a time limit or not, productive or not. A single list of tags
mixes them all.

The maintainer's use case: **productive time vs game time, per day.**

## The options

1. **Several tags per app, the chart per tag set.** What is built (2026-12-18). The
   filter is easy. The chart is right, but unreadable with many tags per app.
2. **At most one tag per app.** `app.tag_id`, no `app_tag` table: much less code. But
   one way to split only: "favourite" has nowhere to go next to "game".
3. **A tag tree.** Each tag can have sub-tags, and each app is in one leaf tag. The
   chart picks how deep to unfold: "productivity", or "dev" vs "browser" inside it.
   This answers "productive vs game" directly. But it is still one way to split.
4. **Tag groups.** A tag group is one way to split the apps, and its tags are the
   parts: "Category" (game, dev, browser…), "Favourite" (yes), "Purpose" (productive,
   leisure). An app has **at most one tag per group**, so it can have no tag, or
   several from different groups. The chart picks a group: its tags, plus "No
   <group>", are a partition. The filter keeps any mix of tags, across groups.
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

- **Option 4 is option 5 without the two types that don't split.** A category field is
  a tag group. A boolean is a group with one tag: "Favourite", or not set. A
  multi-select brings back the tag sets of option 1. It can be replaced by one
  one-tag group per choice ("co-op", "with friends"): each of those still splits the
  apps cleanly. A number, such as a time limit, doesn't split the apps at all. It is
  a setting of an app or a tag, read by another feature (a limit, a goal). To split
  by it, it would first need ranges.
- **Option 4 contains option 2 and the main tag.** One group is option 2. When the
  chart picks a group, the app's tag in that group is its main tag for that chart.
- **Option 3 can come later, inside option 4**: a parent for each tag, inside its
  group. Until then, "productive vs game" is a second group ("Purpose") next to
  "Category". The cost: nothing makes the two agree, so an app can be "dev" and
  "leisure". A tree is worth it only if two levels are needed often.
- **The filter keeps what makes it convenient.** The picker would list the groups,
  then their tags, then the apps.
- **What the per-tag view becomes.** The control lists "Per app" and one entry per
  group. `tagSetOf` (`useFilters.ts`) returns the app's tag in the chosen group, or
  "No <group>". The rest of the view stays.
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
- **Today**, without any of this: "Per tag" with the "Day" bucket shows dev, office
  and browser against game, but the reader adds up "productive" by eye.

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

The risk is the number of rows drawn. In the picker, every app shows once per group
(under its tag, or "No <group>"): apps × groups rows, 64 × 3 today. On the Apps page,
one tag popover per app and group. Both are measured when built.

## Open

- **The picker** (2026-12-20): a group selector inside the picker shows one group's
  tags and their apps. The label shows the chips of that group only, then the other
  ticked apps. Changing the group keeps the ticked apps and redraws the label. A
  segmented control or a dropdown for the selector, if a user gets many groups: open.
- **Default groups**: only those the poller can fill for every user, from what it
  reads (the exe's path). A group like "Purpose" can't be filled for the users' old
  apps, so it isn't suggested.
- **The words**: "tag groups" in the UI, or groups shown as columns of the apps, as
  Notion shows a database's properties.
- **A tag's label**: the group's name before it ("Favourite: yes"), or the tag alone
  with something that shows its group.
- **Colours**: on the tag, or on the group.
- **A tag tree** inside a group (option 3): not before two levels are needed often.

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
