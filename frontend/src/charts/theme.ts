/*
Chartjs doesn't read our CSS, it needs real color strings to build graphs.
So we import the CSS values as JS variables.
*/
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

export function chartTheme() {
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
