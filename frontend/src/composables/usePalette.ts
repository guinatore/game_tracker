import { computed, ref } from 'vue'
import { DEFAULT_PALETTE_ID, findPalette, seriesColors } from '@/charts/palettes'
import { readStorage, writeStorage } from '@/utils/storage'

/*
The chart palette picked on the Settings page, and whether its order is
reversed, shared by every chart.

Kept in localStorage (utils/storage.ts). Without storage, the default palette
in its own order.
*/

const STORAGE_KEY = 'game-tracker.palette'
const REVERSED_STORAGE_KEY = 'game-tracker.palette-reversed'

// Module state: one palette for the whole app, read once at load.
const paletteId = ref(readStorage(STORAGE_KEY) ?? DEFAULT_PALETTE_ID)
const reversed = ref(readStorage(REVERSED_STORAGE_KEY) === 'true')

// A stored id that no longer exists (a palette removed since) falls back to the default.
const palette = computed(() => findPalette(paletteId.value) ?? findPalette(DEFAULT_PALETTE_ID)!)

/* Called inside a computed, it makes that computed follow palette changes. */
export function currentSeriesColors(count?: number): string[] {
  return seriesColors(palette.value, reversed.value, count)
}

export function usePalette() {
  function selectPalette(id: string): void {
    paletteId.value = id
    writeStorage(STORAGE_KEY, id)
  }

  function setReversed(value: boolean): void {
    reversed.value = value
    writeStorage(REVERSED_STORAGE_KEY, String(value))
  }

  return { palette, selectPalette, reversed, setReversed }
}
