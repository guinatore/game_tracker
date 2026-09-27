/*
Chart.js finds its parts by name at runtime, so the bundler cannot see them.
Only what we register below ends up in the build.
 */
import { ArcElement, Chart, DoughnutController, Tooltip } from 'chart.js'

let registered = false

export function registerChartJs(): void {
  if (registered) return

  Chart.register(ArcElement, DoughnutController, Tooltip)

  registered = true
}
