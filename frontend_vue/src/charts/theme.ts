/*
Chartjs doesn't read our CSS, it needs real color strings to build graphs.
So we import the CSS values as JS variables.
*/

function token(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim()
}

export function seriesPalette(): string[] {
  return [
    token('--series-1'),
    token('--series-2'),
    token('--series-3'),
    token('--series-4'),
    token('--series-5'),
    token('--series-6'),
    token('--series-7'),
    token('--series-8'),
  ]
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
