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
export function seriesPalette(count?: number): string[] {
  return currentSeriesColors(count)
}

/*
The colours of the charts' grid, text and tooltips, read from the CSS.

Vue redraws a chart when a value it read changes. It can't see the CSS colours
change with dark or light, so this also reads the mode: switching it redraws the
charts. `void` reads the value and throws it away, only the read matters.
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

export type ChartTheme = ReturnType<typeof chartTheme>

/* The tooltip's look, the same on every chart. */
export function tooltipTheme(theme: ChartTheme) {
  return {
    backgroundColor: theme.surface,
    borderColor: theme.axis,
    borderWidth: 1,
    titleColor: theme.textPrimary,
    bodyColor: theme.textSecondary,
    footerColor: theme.textPrimary,
    padding: 10,
  }
}
