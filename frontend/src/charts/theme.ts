/*
Chartjs doesn't read our CSS, it needs real color strings to build graphs.
So we import the CSS values as JS variables.
*/
import { colorMode } from '@/composables/useColorMode'
import { currentSeriesColors } from '@/composables/usePalette'

function token(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim()
}

/*
The series colours of the palette picked in the Settings page (charts/palettes.ts).
Reactive: a computed that calls this is computed again when the palette changes.
*/
export function seriesPalette(): string[] {
  return currentSeriesColors.value
}

/*
The chart chrome's colours from the CSS tokens, which change with dark or light.
Reading colorMode makes a computed that calls this run again on a mode change:
getComputedStyle alone is not reactive.
*/
export function chartTheme() {
  void colorMode.value
  return {
    surface: token('--surface-1'),
    textPrimary: token('--text-primary'),
    textSecondary: token('--text-secondary'),
    textMuted: token('--text-muted'),
    grid: token('--grid'),
    axis: token('--axis'),
    border: token('--border'),
    other: token('--series-other'),
  }
}
