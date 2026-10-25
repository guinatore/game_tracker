import { seriesPalette, chartTheme } from './theme'

export const OTHER_LABEL = 'Other'

export interface Slice {
  name: string
  seconds: number
  color: string
}

export interface RankedEntries {
  /* The largest entries, each with its own colour, largest first. */
  named: Slice[]
  /* Everything else, for the caller to fold into "Other". */
  rest: { name: string; seconds: number }[]
}


// Rank entries by time and colour the top ones. Every chart goes through this,
// so given the same totals an app gets the same colour in each of them.
export function rankEntries(
  entries: { name: string; seconds: number }[],
  maxNamed = 7,
): RankedEntries {
  const palette = seriesPalette()
  const theme = chartTheme()

  const sorted = [...entries].sort((a, b) => b.seconds - a.seconds)

  return {
    named: sorted.slice(0, maxNamed).map((entry, index) => ({
      name: entry.name,
      seconds: entry.seconds,
      color: palette[index] ?? theme.other,
    })),
    rest: sorted.slice(maxNamed),
  }
}


// Build slices from raw data, and group the smallest slices in a single "Other" one
// if there are too many.
export function toSlices(
  entries: { name: string; seconds: number }[],
  maxNamed = 7,
): Slice[] {
  const { named, rest } = rankEntries(entries, maxNamed)

  if (rest.length === 0) return named

  return [
    ...named,
    {
      name: OTHER_LABEL,
      seconds: rest.reduce((sum, entry) => sum + entry.seconds, 0),
      color: chartTheme().other,
    },
  ]
}
