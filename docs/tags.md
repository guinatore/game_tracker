# Tags

Written on 2026-12-16, with the Dashboard filters (`docs/filters.md`), before the code.

Decided:

- **An app can have several tags.** That suits the filter, not the charts: the options
  and their use cases are in `docs/tag-groups.md` (2026-12-20).
- **The poller suggests, then never touches.** When it first resolves an app, the poller
  gives it the tags its rules suggest. After that the tags are the user's: a removed tag
  stays removed.
- **The user creates, renames and deletes tags** on the Tags page (2026-12-18), and the
  tag groups, one panel each (2026-12-21). A default
  tag can be renamed, not deleted: the poller suggests it by its key. Whether to allow
  it is held (`todo.md`).
- **Names are unique, case ignored** (2026-12-18): "Game" can't sit beside "game".
  SQLite's NOCASE folds only A to Z, so "Été" and "été" can. Since the tag groups
  (2026-12-20), a tag's name is unique inside its group, and a group's name among
  the groups.
- **Each tag is in a tag group** (2026-12-20, `docs/tag-groups.md`). The default tags
  are in the default group, Category.
- **Two tables**: `tag (id, name, default_key, color, tag_group_id)` and `app_tag
  (app_id, tag_group_id, tag_id)`, with `(app_id, tag_group_id)` as primary key: at
  most one tag per app and group. `app_tag` declares references to the app and to the
  tag's `(tag_group_id, id)`, so the group it repeats is the tag's. Not a JSON array on `app`: renaming a tag is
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
  was removed in #52). A Store app's path is its own exe's
  (`docs/apps.md`, "Windows packages"), so only the ones in Windows' folder get "system".
- The poller sets `app.store` to 'steam' only for an exe under `steamapps\common`
  (`poller/store/steam.py`), so the path is enough, and it is known when the app is
  added. Rain World, Celeste and TheGame have no store in prod yet: an app's store is
  read when it runs, and they haven't run since the Steam lookup shipped.
- 20 prod apps have no exe path (2026-12-17): #45 created them from old session names,
  and none has run since 22 Nov. The path rules can't suggest their tags: they are
  tagged by hand (2026-12-18).

## How the default tags reach the table and the apps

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
  never touches a known app's tags: no flag is needed.
- Open: a person's tag and a later default tag with the same name. `name` is unique, so
  that migration has to either give the key to the person's tag or rename one of them.

## Editing tags

`GET /api/tag-groups` lists every tag group, the default one first, then by name, with
`tag_group_id`, `name`, `is_default` and `tags`: its tags by name, case ignored, each
with `tag_id`, `name`, `color`, `is_default` and `app_ids`, the ids of its apps (`[]`
for none). The tags are ordered inside `json_group_array()`, which needs SQLite 3.44.
`POST /api/tag-groups` with `{"name": "..."}` creates a group, `PUT
/api/tag-groups/{tag_group_id}/name` renames one, and `DELETE
/api/tag-groups/{tag_group_id}` deletes a group, its tags and their `app_tag` rows in one
transaction: 204, 404 for an unknown group, 409 when another group has the name, case
ignored, or when deleting the default group.

`POST /api/tag-groups/{tag_group_id}/tags` with `{"name": "..."}` creates a tag
in a group, `PUT /api/tags/{tag_id}/name` with the same body renames one, and
`DELETE /api/tags/{tag_id}` deletes a tag and its `app_tag` rows in one transaction.
The name is trimmed; a blank one is refused (422). All three return no content (204):
404 for an unknown tag or group, 409 when another tag of the group has the name, case
ignored, or when deleting a default tag. Which apps have
a tag is changed through the apps' routes (`docs/apps.md`).

Each tag has a `color`, a name from `TagColor` (`backend/api/tags.py`), or `null` for
none. `PUT /api/tags/{tag_id}/color` with `{"color": "blue"}` sets it, `null` removes it:
204, 404 for an unknown tag, 422 for a name the list doesn't have.

## Colours

Decided on 2026-12-18. A tag's colour must not change with the chart palette, nor clash
with the colour mode, nor be louder than the other tags'.

- **The DB stores a name** (`'blue'`), not a hex value: one hex can't read well on both
  the dark and the light background. The frontend draws each name in each mode.
- **A name is a hue**; the mode sets the lightness and the chroma, the same for every
  hue (`--tag-lightness`, `--tag-chroma` in `tokens.css`, in OKLCH, a colour space where
  equal lightness looks equally light). So no tag stands out, and switching the mode
  keeps each tag's hue, darker on white.
- **Chips**: the text in the tag's colour, its fill and border faint mixes of it
  (`.chip[data-tag-color]` in `base.css`). A tag with no colour keeps the neutral chip.

Measured on 2026-12-18 with `scripts/tag_colors.py`, the colour as text on a chip's
background (`--surface-2`), by WCAG contrast (4.5:1 is the usual minimum for small text).
Every colour is inside sRGB, so none is clipped. The script's colours are the ones Edge
draws: the 8 light-mode swatches' pixels match its values exactly.

| Mode | Lightness, chroma | Contrast |
|---|---|---|
| dark, on #222221 | 78%, 0.10 | 7.6 to 8.3 |
| light, on #ffffff | 52%, 0.09 | 5.3 to 5.8 |

In light mode, a chroma of 0.12 put orange, yellow and teal outside sRGB.

