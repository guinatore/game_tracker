import { watchEffect } from 'vue'
import { currentSeriesColors } from '@/composables/usePalette'
import './styles.css'

/*
Temporary: the style experiments of docs/style.md. The todo.md item "style: pick a
direction" removes this folder once one is chosen.

?style=NAME in the URL sets <html data-style="NAME">, which turns on that style's rules
in styles.css: aurora, sky, icons, pixel. The router uses hash URLs, so the query stays
across pages: http://localhost:5173/?style=sky#/dashboard.
?hour=19.5 shows the sky at that hour of today, instead of now.
*/

const params = new URLSearchParams(location.search)
const root = document.documentElement
const style = params.get('style')
if (style) root.dataset.style = style

// The palette's first three colours, for the aurora's glows. Follows the Settings page.
watchEffect(() => {
  currentSeriesColors.value.slice(0, 3).forEach((color, i) => {
    root.style.setProperty(`--glow-${i + 1}`, color)
  })
})

// Placeholder position: the sun's height depends on it. Paris.
const LATITUDE = 48.85
const LONGITUDE = 2.35
// The sky's colours by the sun's height in degrees, from below the horizon to the day:
// [height, top of the page, bottom of the page]. Between two rows, a mix of both.
const SKY: [number, string, string][] = [
  [-18, '#060a1c', '#0c1636'], // night
  [-6, '#0b1030', '#35204a'], // blue hour
  [0, '#171533', '#6e2a2a'], // sunset, sunrise
  [8, '#123048', '#5a4228'], // golden hour
  [25, '#0b3644', '#0e5058'], // day
]
const SKY_REFRESH_MS = 60_000

/*
The sun's height above the horizon, in degrees, at a date. Approximate (a few minutes
off): the declination's cosine fit, no equation of time.
*/
function sunHeight(date: Date): number {
  const rad = Math.PI / 180
  const dayOfYear =
    (Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()) -
      Date.UTC(date.getFullYear(), 0, 0)) /
    86_400_000
  // The sun's latitude: +23.44° at the June solstice, -23.44° at December's.
  const declination = -23.44 * Math.cos(rad * (360 / 365) * (dayOfYear + 10))
  // 0° at solar noon, 15° per hour.
  const solarHours = date.getUTCHours() + date.getUTCMinutes() / 60 + LONGITUDE / 15
  const hourAngle = 15 * (solarHours - 12)
  const sine =
    Math.sin(LATITUDE * rad) * Math.sin(declination * rad) +
    Math.cos(LATITUDE * rad) * Math.cos(declination * rad) * Math.cos(hourAngle * rad)
  return Math.asin(sine) / rad
}

function skyAt(height: number): [string, string] {
  const next = SKY.findIndex(([h]) => h > height)
  if (next === -1) return [SKY.at(-1)![1], SKY.at(-1)![2]]
  if (next === 0) return [SKY[0][1], SKY[0][2]]
  const [h0, top0, bottom0] = SKY[next - 1]
  const [h1, top1, bottom1] = SKY[next]
  const weight = Math.round((100 * (height - h0)) / (h1 - h0))
  const mix = (a: string, b: string) => `color-mix(in oklab, ${b} ${weight}%, ${a})`
  return [mix(top0, top1), mix(bottom0, bottom1)]
}

function paintSky(): void {
  const hour = params.get('hour')
  const date = new Date()
  if (hour !== null) date.setHours(0, Number(hour) * 60, 0, 0)
  const [top, bottom] = skyAt(sunHeight(date))
  root.style.setProperty('--sky-top', top)
  root.style.setProperty('--sky-bottom', bottom)
}

if (style === 'sky') {
  paintSky()
  setInterval(paintSky, SKY_REFRESH_MS)
}
