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
  Legend,
  LinearScale,
  Tooltip,
} from 'chart.js'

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

  registered = true
}
