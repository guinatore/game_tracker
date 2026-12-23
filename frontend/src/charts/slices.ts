import { seriesPalette, chartTheme } from './theme'
export const OTHER_LABEL = 'Other'

/* An entry with less than this share of the total is folded into "Other". */
const NAMED_MIN_SHARE = 0.01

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
export function rankEntries(entries: Entry[]): RankedEntries {
  const sorted = [...entries].sort((a, b) => b.seconds - a.seconds)
  const total = sorted.reduce((sum, entry) => sum + entry.seconds, 0)
  const named = sorted.filter((entry) => entry.seconds >= NAMED_MIN_SHARE * total)
  const palette = seriesPalette(named.length)

  return {
    named: named.map((entry, index) => ({ ...entry, color: palette[index] })),
    rest: sorted.slice(named.length),
  }
}


// Build slices from raw data, and group the smallest slices in a single "Other" one
// if there are too many.
export function toSlices(entries: Entry[]): Slice[] {
  const { named, rest } = rankEntries(entries)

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
