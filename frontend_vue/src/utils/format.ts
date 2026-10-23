/* Duration formatting. Seconds in, human-readable out. */

interface DurationParts {
  hours: number
  minutes: number
  seconds: number
}

function split(totalSeconds: number): DurationParts {
  const total = Math.max(0, Math.floor(totalSeconds))
  return {
    hours: Math.floor(total / 3600),
    minutes: Math.floor((total % 3600) / 60),
    seconds: total % 60,
  }
}

/**
 * Full precision, for a ticking chronometer: "2h 14m 07s", "14m 07s", "07s".
 * Units below the largest are zero-padded so the text stops jittering as it ticks.
 */
export function formatDuration(totalSeconds: number): string {
  const { hours, minutes, seconds } = split(totalSeconds)
  const pad = (n: number) => String(n).padStart(2, '0')

  if (hours > 0) return `${hours}h ${pad(minutes)}m ${pad(seconds)}s`
  if (minutes > 0) return `${minutes}m ${pad(seconds)}s`
  return `${seconds}s`
}

/** Compact, for stat tiles and legends where seconds are noise: "2h 14m", "14m". */
export function formatShort(totalSeconds: number): string {
  const { hours, minutes } = split(totalSeconds)
  const pad = (n: number) => String(n).padStart(2, '0')

  if (hours > 0) return `${hours}h ${pad(minutes)}m`
  if (minutes > 0) return `${minutes}m`
  return `${Math.max(0, Math.floor(totalSeconds))}s`
}

/** Decimal hours, for tooltips: "2.24 h". */
export function formatHours(totalSeconds: number): string {
  return `${(totalSeconds / 3600).toFixed(2)} h`
}

export function formatPercent(fraction: number): string {
  return `${(fraction * 100).toFixed(fraction < 0.1 ? 1 : 0)}%`
}
