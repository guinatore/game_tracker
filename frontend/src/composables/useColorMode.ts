import { ref } from 'vue'

/*
Dark or light, picked on the Settings page. The light colours are the
:root[data-theme="light"] block of tokens.css: this sets that attribute.

Kept in localStorage like the palette (per browser and per origin). Applied when
this module loads, before the app mounts: the page never shows the wrong mode first.
*/

export type ColorMode = 'dark' | 'light'

const STORAGE_KEY = 'game-tracker.color-mode'

function readStored(): ColorMode {
  try {
    return localStorage.getItem(STORAGE_KEY) === 'light' ? 'light' : 'dark'
  } catch {
    return 'dark'
  }
}

function applyToDocument(mode: ColorMode): void {
  document.documentElement.dataset.theme = mode
}

/* Read by chartTheme(): a chart's computed then follows a mode change. */
export const colorMode = ref<ColorMode>(readStored())
applyToDocument(colorMode.value)

export function setColorMode(mode: ColorMode): void {
  // The attribute first: the charts' computeds read the CSS values when the ref
  // change makes them run again.
  applyToDocument(mode)
  colorMode.value = mode
  try {
    localStorage.setItem(STORAGE_KEY, mode)
  } catch {
    // Kept for this page load only.
  }
}
