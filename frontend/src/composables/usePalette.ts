import { computed, ref } from 'vue'
import { DEFAULT_PALETTE_ID, findPalette, seriesColors } from '@/charts/palettes'

/*
The chart palette picked on the Settings page, and whether its order is
reversed, shared by every chart.

Kept in localStorage: per browser and per origin, so the dev frontend (:5173)
and the prod one (:8765) each keep their own. Storage can be missing or
throw (private window, blocked site data): the default palette, in its own
order, is used then.
*/

const STORAGE_KEY = 'game-tracker.palette'
const REVERSED_STORAGE_KEY = 'game-tracker.palette-reversed'

function readStored(key: string): string | null {
  try {
    return localStorage.getItem(key)
  } catch {
    return null
  }
}

function store(key: string, value: string): void {
  try {
    localStorage.setItem(key, value)
  } catch {
    // Kept for this page load only.
  }
}

// Module state: one palette for the whole app, read once at load.
const paletteId = ref(readStored(STORAGE_KEY) ?? DEFAULT_PALETTE_ID)
const reversed = ref(readStored(REVERSED_STORAGE_KEY) === 'true')

// A stored id that no longer exists (a palette removed since) falls back to the default.
const palette = computed(() => findPalette(paletteId.value) ?? findPalette(DEFAULT_PALETTE_ID)!)

/* Reading it inside a computed makes that computed follow palette changes. */
export const currentSeriesColors = computed(() => seriesColors(palette.value, reversed.value))

export function usePalette() {
  function selectPalette(id: string): void {
    paletteId.value = id
    store(STORAGE_KEY, id)
  }

  function setReversed(value: boolean): void {
    reversed.value = value
    store(REVERSED_STORAGE_KEY, String(value))
  }

  return { palette, selectPalette, reversed, setReversed }
}
