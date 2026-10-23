import { seriesPalette, chartTheme } from './theme'

export const OTHER_LABEL = 'Other'

export interface Slice {
  name: string
  seconds: number
  color: string
}


// Build slices from raw data, and group the smallest slices in a single "Other" one 
// if there are too many.
export function toSlices(
  entries: { name: string; seconds: number }[],
  maxNamed = 7,
): Slice[] {
  const palette = seriesPalette()
  const theme = chartTheme()

  const sorted = [...entries].sort((a, b) => b.seconds - a.seconds)
  const named = sorted.slice(0, maxNamed)
  const rest = sorted.slice(maxNamed)

  const slices: Slice[] = named.map((entry, index) => ({
    name: entry.name,
    seconds: entry.seconds,
    color: palette[index] ?? theme.other,
  }))

  if (rest.length > 0) {
    slices.push({
      name: OTHER_LABEL,
      seconds: rest.reduce((sum, entry) => sum + entry.seconds, 0),
      color: theme.other,
    })
  }

  return slices
}