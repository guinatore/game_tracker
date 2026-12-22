import { seriesPalette, chartTheme } from './theme'
import { SERIES_COUNT } from './palettes'

export const OTHER_LABEL = 'Other'

/*
The time of what a chart shows: an app (key: its app_id) or a group of apps. The key
tells them apart: two apps can share a name.
*/
export interface Entry {
  key: number | string
  name: string
  seconds: number
}

/* A coloured entry. key null: the "Other" slice, and `folded` the entries it sums. */
export interface Slice {
  key: Entry['key'] | null
  name: string
  seconds: number
  color: string
  folded?: Entry[]
}

export interface RankedEntries {
  /* The largest entries, each with its own colour, largest first. */
  named: (Entry & { color: string })[]
  /* Everything else, for the caller to fold into "Other". */
  rest: Entry[]
}


// Rank entries by time and colour the top ones. Every chart goes through this,
// so given the same totals an app gets the same colour in each of them.
export function rankEntries(entries: Entry[], maxNamed = SERIES_COUNT): RankedEntries {
  const palette = seriesPalette()
  const theme = chartTheme()

  const sorted = [...entries].sort((a, b) => b.seconds - a.seconds)

  return {
    named: sorted.slice(0, maxNamed).map((entry, index) => ({
      ...entry,
      color: palette[index] ?? theme.other,
    })),
    rest: sorted.slice(maxNamed),
  }
}


// Build slices from raw data, and group the smallest slices in a single "Other" one
// if there are too many.
export function toSlices(entries: Entry[], maxNamed = SERIES_COUNT): Slice[] {
  const { named, rest } = rankEntries(entries, maxNamed)

  if (rest.length === 0) return named

  return [
    ...named,
    {
      key: null,
      name: OTHER_LABEL,
      seconds: rest.reduce((sum, entry) => sum + entry.seconds, 0),
      color: chartTheme().other,
      folded: rest,
    },
  ]
}
