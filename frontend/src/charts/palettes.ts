/*
The chart palettes: the colours given to apps by rank, in every chart and on the
top apps tiles. The app ranked first gets the first colour. Apps past
SERIES_COUNT are folded into "Other", which keeps its own neutral colour
(--series-other in tokens.css).
*/

/* One colour per named app: the charts fold the rest into "Other". */
export const SERIES_COUNT = 7

export interface Palette {
  id: string
  name: string
  /*
   * categorical: `colors` are taken as is, in order.
   * gradient: `colors` are stops, evenly spaced; the series colours are sampled
   * along them, the first stop for the first app, the last stop for the last.
   */
  kind: 'categorical' | 'gradient'
  colors: string[]
}

export const DEFAULT_PALETTE_ID = 'default'

export const PALETTES: Palette[] = [
  {
    id: DEFAULT_PALETTE_ID,
    name: 'Default',
    kind: 'categorical',
    colors: ['#3987e5', '#d95926', '#199e70', '#c98500', '#d55181', '#008300', '#9085e9', '#e66767'],
  },
  {
    // matplotlib's viridis, from yellow to purple. Its darkest end (#440154) is
    // left out: it disappears on the dark background.
    id: 'viridis',
    name: 'Viridis',
    kind: 'gradient',
    colors: ['#fde725', '#5ec962', '#21918c', '#3b528b', '#472d7b'],
  },
]

export function findPalette(id: string): Palette | undefined {
  return PALETTES.find((palette) => palette.id === id)
}

/* The SERIES_COUNT colours a palette gives, first app first. */
export function seriesColors(palette: Palette): string[] {
  if (palette.kind === 'categorical') return palette.colors.slice(0, SERIES_COUNT)
  return Array.from({ length: SERIES_COUNT }, (_, index) =>
    colorAt(palette.colors, index / (SERIES_COUNT - 1)),
  )
}

/* The colour at t (0 to 1) along evenly spaced stops, mixed in sRGB. */
function colorAt(stops: string[], t: number): string {
  const position = t * (stops.length - 1)
  const index = Math.min(Math.floor(position), stops.length - 2)
  const from = hexToRgb(stops[index])
  const to = hexToRgb(stops[index + 1])
  const local = position - index
  return rgbToHex(from.map((channel, i) => channel + (to[i] - channel) * local))
}

function hexToRgb(hex: string): number[] {
  const value = parseInt(hex.slice(1), 16)
  return [(value >> 16) & 255, (value >> 8) & 255, value & 255]
}

function rgbToHex(rgb: number[]): string {
  return '#' + rgb.map((channel) => Math.round(channel).toString(16).padStart(2, '0')).join('')
}
