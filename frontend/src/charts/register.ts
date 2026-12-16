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
} from 'chart.js'

declare module 'chart.js' {
  interface InteractionModeMap {
    segmentOrBar: InteractionModeFunction
  }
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

  registered = true
}
