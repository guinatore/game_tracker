import { computed, ref } from 'vue'
import { DEFAULT_PALETTE_ID, findPalette, seriesColors } from '@/charts/palettes'

/*
The chart palette picked on the Settings page, shared by every chart.

Kept in localStorage: per browser and per origin, so the dev frontend (:5173)
and the prod one (:8765) each keep their own. Storage can be missing or
throw (private window, blocked site data): the default palette is used then.
*/

const STORAGE_KEY = 'game-tracker.palette'

function readStored(): string {
  try {
    return localStorage.getItem(STORAGE_KEY) ?? DEFAULT_PALETTE_ID
  } catch {
    return DEFAULT_PALETTE_ID
  }
}

// Module state: one palette for the whole app, read once at load.
const paletteId = ref(readStored())

// A stored id that no longer exists (a palette removed since) falls back to the default.
const palette = computed(() => findPalette(paletteId.value) ?? findPalette(DEFAULT_PALETTE_ID)!)

/* Reading it inside a computed makes that computed follow palette changes. */
export const currentSeriesColors = computed(() => seriesColors(palette.value))

export function usePalette() {
  function selectPalette(id: string): void {
    paletteId.value = id
    try {
      localStorage.setItem(STORAGE_KEY, id)
    } catch {
      // Kept for this page load only.
    }
  }

  return { palette, selectPalette }
}
