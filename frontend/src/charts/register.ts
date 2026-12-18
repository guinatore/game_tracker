/*
Chart.js finds its parts by name at runtime, so the bundler cannot see them.
Only what we register below ends up in the build.
 */
import {
  ArcElement,
  BarController,
  BarElement,
  CategoryScale,
  Chart,
  DoughnutController,
  Interaction,
  Legend,
  LinearScale,
  Tooltip,
  type InteractionModeFunction,
  type TooltipPositionerFunction,
} from 'chart.js'

declare module 'chart.js' {
  interface InteractionModeMap {
    segmentOrBar: InteractionModeFunction
  }
  interface TooltipPositionerMap {
    barMiddle: TooltipPositionerFunction<'bar'>
  }
}

/*
The middle of the hovered bars, top to base: a segment's own middle, or the whole
bar's. Chart.js's own positioners use a bar's top (its `y`).
*/
const barMiddle: TooltipPositionerFunction<'bar'> = (items) => {
  const bars = items.map(({ element }) => (element as BarElement).getProps(['x', 'y', 'base']))
  // Canvas pixels grow downwards: the top is the smallest y, the base the largest.
  // A bar without a value (null y) has no height: its top is its base.
  const top = Math.min(...bars.map((bar) => bar.y ?? bar.base))
  const base = Math.max(...bars.map((bar) => bar.base))
  const x = bars[0]?.x
  return x == null ? false : { x, y: (top + base) / 2 }
}

/* The hovered segment of a stacked bar; elsewhere in its column, the whole bar. */
const segmentOrBar: InteractionModeFunction = (chart, e, options, useFinalPosition) => {
  const segment = Interaction.modes.point(chart, e, options, useFinalPosition)
  return segment.length > 0
    ? segment
    : Interaction.modes.index(chart, e, { ...options, intersect: false }, useFinalPosition)
}

let registered = false

export function registerChartJs(): void {
  if (registered) return

  // Colours change in a tenth of a second (1 s by default), so the series of a
  // hovered legend entry stands out at once. Sizes keep their default animation.
  Chart.defaults.set('animations.colors', { duration: 100 })

  Chart.register(
    // Doughnut
    ArcElement,
    DoughnutController,
    // Stacked bars over time
    BarController,
    BarElement,
    CategoryScale,
    LinearScale,
    // Shared. The legend also hides a series on click, with no code of ours.
    Legend,
    Tooltip,
  )
  Interaction.modes.segmentOrBar = segmentOrBar
  Tooltip.positioners.barMiddle = barMiddle

  registered = true
}
