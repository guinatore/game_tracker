import { ref } from 'vue'
import { readStorage, writeStorage } from '@/utils/storage'

/*
Dark or light, picked on the Settings page. The light colours are the
:root[data-theme="light"] block of tokens.css: this sets that attribute.

Kept in localStorage like the palette (utils/storage.ts). Applied when
this module loads, before the app mounts: the page never shows the wrong mode first.
*/

export type ColorMode = 'dark' | 'light'

const STORAGE_KEY = 'game-tracker.color-mode'

function applyToDocument(mode: ColorMode): void {
  document.documentElement.dataset.theme = mode
}

/* chartTheme() reads it, so switching the mode redraws the charts. */
export const colorMode = ref<ColorMode>(readStorage(STORAGE_KEY) === 'light' ? 'light' : 'dark')
applyToDocument(colorMode.value)

export function setColorMode(mode: ColorMode): void {
  // The page's colours first: changing colorMode below redraws the charts, which
  // read those colours.
  applyToDocument(mode)
  colorMode.value = mode
  writeStorage(STORAGE_KEY, mode)
}
