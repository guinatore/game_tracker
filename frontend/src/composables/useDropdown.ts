import { onScopeDispose } from 'vue'

/*
A popover that closes when anything outside it scrolls. The .dropdown class (base.css)
places it at its button. Call onToggle from the popover's @toggle.
*/
export function useDropdown() {
  let popover: HTMLElement | undefined

  function closeOnScroll(event: Event): void {
    // A scroll inside the list keeps it open.
    if (!popover?.contains(event.target as Node)) popover?.hidePopover()
  }

  function onToggle(event: ToggleEvent): void {
    // Scroll events don't bubble: listening in the capture phase sees every one, the
    // page's and each element's. Only while open: the Apps page has a dropdown per row.
    if (event.newState === 'open') {
      popover = event.target as HTMLElement
      document.addEventListener('scroll', closeOnScroll, { capture: true, passive: true })
    } else {
      popover = undefined
      document.removeEventListener('scroll', closeOnScroll, { capture: true })
    }
  }

  // A row removed while its list is open: the popover closes without a toggle event.
  onScopeDispose(() => document.removeEventListener('scroll', closeOnScroll, { capture: true }))

  return { onToggle }
}
