/*
localStorage, per browser and per origin: the dev frontend (:5173) and the prod
one (:8765) each keep their own settings. A browser can block it (private window,
site data blocked): a setting then shows its default, and a change applies but is
lost when the page reloads.
*/

export function readStorage(key: string): string | null {
  try {
    return localStorage.getItem(key)
  } catch {
    return null
  }
}

export function writeStorage(key: string, value: string): void {
  try {
    localStorage.setItem(key, value)
  } catch {
    // Not saved: the change applies until the page reloads.
  }
}
