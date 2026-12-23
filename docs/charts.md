# Charts: named apps and "Other"

Decided on 2026-12-23. Which apps the charts name, each with its own colour, and how the
doughnut's legend shows the rest.

## What it's for

See every app's time on the Dashboard. The charts named the 7 apps with the most time
and summed the rest into "Other": from 7 days up, "Other" held 12 to 15% of the time on
prod (2026-12-20), a big grey bar in Activity over time, with no way to see its apps.

## Named apps

- **An app is named when it has at least 1% of the time** the chart shows
  (`NAMED_MIN_SHARE` in `charts/slices.ts`), with no maximum. Each chart ranks its own
  entries: the doughnut and Activity over time the period's, the Timeline the day's.
- **Colours**: a palette of distinct colours starts over after its last one (Default has
  8, Pastel 7), so the 9th app shares the 1st's colour; the legend and the hover tell
  them apart. A gradient is sampled at as many points as there are named apps, so an
  app's colour can change with the period. The top apps tiles take their colours from
  the same ranking.

On prod, by session start (2026-12-23):

| Period | Apps | Named | "Other" |
|---|---|---|---|
| 1 day | 14 | 8 | 1% |
| 7 days | 32 | 10 | 2% |
| 30 days | 46 | 11 | 4% |
| 12 months | 56 | 14 | 4% |

The simulated year is flatter: 15 to 21 apps named, "Other" at 6 to 21%.

**Cost**: more series to draw. `scripts/time_page.py` on the simulated year, 12 months
then Day (365 buckets), median of 7 rounds: main-thread work 299 → 633 ms, longest task
61 → 150 ms, with 20 series instead of 8. Accepted: a year by day is an edge case.

Not chosen:

- **A fixed count**: right for one period, too few for a long one.
- **A count picked on the Settings page**: the same, set once for every period.
- **A maximum of the palette's length**, so that no two apps share a colour: on prod, 12
  months would fold apps 9 to 14 back into "Other", 12% of the time instead of 4%.
- **A fixed maximum (12)**: no reason for the number.

## The doughnut's legend

- **It keeps the chart's height** (`DistributionPie.vue`): a page holds the 8 lines that
  fit beside the chart. With more rows, one line is the pager, so 7 named apps and
  "Other" still fit on one page with no pager.
- **The rows**: each slice, then the apps "Other" sums, under it with no colour.
  Hovering one of them highlights the "Other" slice.
- **Back to the first page** when the entries change (a period, a filter, a grouping).
  The keys are compared sorted, so a poll that only reorders the apps keeps the page.
  Hovering a slice whose row is on another page doesn't turn the page: the tooltip
  names it.

Not chosen:

- **A legend that grows** when "Other" unfolds: the panel and the page below it move.
- **A legend that scrolls**: a scrolling element inside a scrolling page.
- **A toggle to unfold "Other"**: the pages show its apps anyway.
