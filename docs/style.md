# Style

Experiments from 2026-12-20, on the `style-experiments` branch: a look of the app's own,
in place of the uniform grey. Nothing is decided yet.

There are two directions, tested apart and not meant to be combined:

- **Colour**: the same app, with colour behind the panels: `aurora`, `sky`.
- **Game**: pixel elements, from a few icons to the whole app: `icons`, `pixel`.

## Trying them

On the branch's dev frontend, put `?style=` before the `#`. The router uses hash URLs, so
the query stays when you change pages:

- `http://localhost:5173/?style=aurora#/dashboard`
- `?style=sky`, and `?style=sky&hour=17.5` for another hour of today
- `?style=icons`, `?style=pixel`

The Settings page's colour mode and palette apply to every style. The code is in its own
folder, `frontend/src/experiments/`: `style.ts` reads the query and sets
`<html data-style>`, and `styles.css` holds one section per style. Outside the folder,
the branch adds one import in `main.ts` and the icons in `App.vue`'s sidebar, hidden
unless a style shows them.

## Colour

![Main, aurora (dark and light), sky at 13:00](images/style/main-aurora.png)

### aurora: the palette behind the page

Three wide radial glows in the palette's first three colours, on a layer fixed behind the
page (`body::before`, `position: fixed`). The panels and the sidebar are 78% opaque, so the
glows show through faintly. Their borders take 28% of the first colour. Picking another
palette changes the background.

- At 22, 15 and 13% the glows didn't show on the 30-day dashboard, as the panels cover
  most of the page. Now 32, 24 and 22%.
- Light mode: the same layer at 35% opacity.
- The charts keep their own background. The glows sit behind the chart panels, not in the
  charts, so the series colours keep their contrast with the panel.

### sky: the time of day

The background is a gradient from the sky's colour at the top of the window to its
colour at the horizon. Both follow the sun's height: deep blue at night, purple at blue
hour, red at sunset and sunrise, golden, then teal by day.

![Sky at sunset and at night (dark), at 13:00 and at sunset (light)](images/style/sky.png)

- **No sunrise or sunset times.** `sunHeight()` (`style.ts`) computes the sun's height
  from the date, the time and a position: the sun's declination, then the hour angle.
  The colours are keyed on that height, so sunrise, sunset and the seasons follow from it.
  On a December noon the sun is low, so the sky is between golden and teal. The formula
  is approximate (no equation of time, up to about 16 minutes off). I wrote it from
  memory, not from a checked source.
- **The position is a placeholder** (Paris). The options: a setting (a city or
  coordinates); the browser's geolocation (it asks permission and uses Windows'
  location service); or the time zone, which is too rough: France is UTC+1 at longitude
  2°E, about 50 minutes off, 1 h 50 in summer time.
- Light mode: the same hues, pale, from CSS relative colours
  (`oklch(from var(--sky-top) 0.95 calc(c * 0.6) h)`), so one list of colours serves both
  modes. The first try, the dark sky at 30% opacity over white, came out grey.
- Repainted once a minute.

## Game

![icons, pixel (dark), pixel (light)](images/style/icons-pixel.png)

### icons: a few pixel icons

Only the sidebar's links get a pixel icon: a heart (Live), bars (Dashboard), an
hourglass (Timeline), a gamepad (Apps), a label (Tags) and a gear (Settings). They are
drawn by hand as rows of `#` and `.` (`pixelArt.ts`), 2 CSS px per pixel, as one SVG
path each (`PixelArt.vue`). Grey, and the accent colour on the current page.

- At that size, a gem for Tags read as a second heart. It is now a label.

### pixel: the whole app

The icons, plus:

- Square corners: the `--radius-*` tokens at 0.
- Panels and tiles framed by four hard shadows, one per side, which leave each corner
  empty: the stepped corner of old game windows. Focused and idle tiles keep their
  colour in the frame.
- A raised bevel on the selected option of a selector.
- Headings, links and selectors in monospace capitals, until there is a pixel font.
- The title in a 5 × 5 pixel font, drawn like the icons.
- Faint stars on the page, white, so they show in dark mode only.
- Two ranges of stepped mountains along the bottom of the window. Each is an SVG mask
  over a layer in `--grid` or `--axis`, so they follow the theme.

![The sidebar, zoomed ×2](images/style/pixel-sidebar-zoom.png)

## Measured

2026-12-20, in headless Edge with software rendering. The 30-day dashboard of the
simulated year, at 1400 × 700, scrolled for 120 frames, twice per style. Main, aurora,
sky and pixel all ran at 16.7 ms between frames (p95 16.8, max 16.8): no frame dropped.
So none of them makes scrolling jank, but this doesn't say how much margin is left.
Before merging one, measure it with a GPU trace in a real window.

## Not tried yet

- **A pixel font.** No Windows font is one (the raster "Terminal" font doesn't render in
  a browser). Candidates under the Open Font License: Silkscreen, Pixelify Sans,
  Press Start 2P. Each is a download, served with the app. Its size isn't checked yet; from
  memory, tens of KB as woff2.
- **Sprites from the games** (Rain World, Minecraft, League, Hollow Knight, Celeste),
  as small touches, like the Scavputer gif on the focused tile. The wikis host them, but
  the studios own them: fine in a private repo, less so in the app the users get.
- **The charts in the pixel style**: Chart.js's font, square points, square legend marks.
- **Pixel art made for the app**: a mascot, empty-state drawings.

## Decision

Pending.
