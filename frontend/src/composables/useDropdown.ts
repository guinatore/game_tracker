import { ref } from 'vue'

/*
A popover under its button. The popover opens in the browser's top layer, not under the
button: place() puts it there, at each opening. The popover takes the .dropdown class
(base.css), its button `ref="button"`, and :style="position".
*/
export function useDropdown() {
  const button = ref<HTMLElement>()
  const position = ref({ top: '0px', left: '0px' })

  function place(): void {
    if (!button.value) return
    const rect = button.value.getBoundingClientRect()
    position.value = { top: `${rect.bottom + 4}px`, left: `${rect.left}px` }
  }

  return { button, position, place }
}
