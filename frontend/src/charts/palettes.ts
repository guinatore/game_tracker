/*
The chart palettes: the colours given to apps by rank, in every chart and on the
top apps tiles. The app ranked first gets the first colour, or the last one
when the order is reversed on the Settings page. Apps past
SERIES_COUNT are folded into "Other", which keeps its own neutral colour
(--series-other in tokens.css).
*/

/* One colour per named app: the charts fold the rest into "Other". */
export const SERIES_COUNT = 7

/* The headings the Settings page lists the palettes under, in this order. */
export const PALETTE_GROUPS = ['Distinct colours', 'Gradients', 'One colour', 'Two colours'] as const

export interface Palette {
  id: string
  name: string
  group: (typeof PALETTE_GROUPS)[number]
  /*
   * categorical: `colors` are taken as is, in order.
   * gradient: `colors` are stops, evenly spaced; the series colours are sampled
   * along them, the first stop for the first app, the last stop for the last.
   */
  kind: 'categorical' | 'gradient'
  colors: string[]
}

export const DEFAULT_PALETTE_ID = 'default'

/*
The gradients from matplotlib (matplotlib.org, "Choosing Colormaps") are listed
from their light end: the top app gets the colour that stands out most on the dark
background. Their darkest end is left out, it disappears on that background.
*/
export const PALETTES: Palette[] = [
  // Distinct colours: each app easy to tell apart.
  {
    // Tells apps apart with colour vision deficiencies too.
    id: DEFAULT_PALETTE_ID,
    name: 'Default',
    group: 'Distinct colours',
    kind: 'categorical',
    colors: ['#3987e5', '#d95926', '#199e70', '#c98500', '#d55181', '#008300', '#9085e9', '#e66767'],
  },
  {
    // matplotlib's Pastel1, its near-white #ffffcc left out.
    id: 'pastel',
    name: 'Pastel',
    group: 'Distinct colours',
    kind: 'categorical',
    colors: ['#fbb4ae', '#b3cde3', '#ccebc5', '#decbe4', '#fed9a6', '#e5d8bd', '#fddaec'],
  },
  {
    // Lizard colors from Rain World, handpicked from wiki
    id: 'lizard',
    name: 'Rain World\'s Lizards',
    group: 'Distinct colours',
    kind: 'categorical',
    colors: ['#ffa217', '#1dd91b', '#00d0c6', '#0776fd', '#7700d6', '#ff13bd', '#ff1f19'],
  },

  // Gradients: matplotlib's perceptually uniform colormaps, and a rainbow.
  {
    id: 'viridis',
    name: 'Viridis',
    group: 'Gradients',
    kind: 'gradient',
    colors: ['#fde725', '#5ec962', '#21918c', '#3b528b', '#472d7b'],
  },
  {
    id: 'plasma',
    name: 'Plasma',
    group: 'Gradients',
    kind: 'gradient',
    colors: ['#f0f921', '#f89540', '#cc4778', '#7e03a8', '#4c02a1'],
  },
  {
    // matplotlib's turbo, its dark purple and dark red ends left out.
    id: 'rainbow',
    name: 'Rainbow',
    group: 'Gradients',
    kind: 'gradient',
    colors: ['#4662d7', '#36aaf9', '#1ae4b6', '#72fe5e', '#c8ef34', '#faba39', '#f66b19', '#cb2a04'],
  },

  // One colour, from light to dark.
  {
    id: 'teal',
    name: 'Teal',
    group: 'One colour',
    kind: 'gradient',
    colors: ['#ccfbf1', '#2dd4bf', '#0d9488', '#115e59'],
  },
  {
    id: 'blue',
    name: 'Blue',
    group: 'One colour',
    kind: 'gradient',
    colors: ['#dbeafe', '#60a5fa', '#2563eb', '#1e3a8a'],
  },
  {
    id: 'rose',
    name: 'Rose',
    group: 'One colour',
    kind: 'gradient',
    colors: ['#ffe4e6', '#fb7185', '#e11d48', '#881337'],
  },

  // Two colours: a straight blend from one to the other.
  {
    // matplotlib's cool.
    id: 'cool',
    name: 'Cool',
    group: 'Two colours',
    kind: 'gradient',
    colors: ['#00ffff', '#ff00ff'],
  },
  {
    // matplotlib's spring.
    id: 'spring',
    name: 'Spring',
    group: 'Two colours',
    kind: 'gradient',
    colors: ['#ffff00', '#ff00ff'],
  },
  {
    id: 'sunset',
    name: 'Sunset',
    group: 'Two colours',
    kind: 'gradient',
    colors: ['#ffc46b', '#8f3bb8'],
  },
  {
    id: 'ocean',
    name: 'Ocean',
    group: 'Two colours',
    kind: 'gradient',
    colors: ['#7ee8fa', '#3a3f9e'],
  },
]

export function findPalette(id: string): Palette | undefined {
  return PALETTES.find((palette) => palette.id === id)
}

/*
The SERIES_COUNT colours a palette gives, first app first. Reversed, the last
app's colour goes to the first app: on a gradient, the dark end first.
*/
export function seriesColors(palette: Palette, reversed = false): string[] {
  const colors =
    palette.kind === 'categorical'
      ? palette.colors.slice(0, SERIES_COUNT)
      : Array.from({ length: SERIES_COUNT }, (_, index) =>
          colorAt(palette.colors, index / (SERIES_COUNT - 1)),
        )
  return reversed ? colors.reverse() : colors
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
