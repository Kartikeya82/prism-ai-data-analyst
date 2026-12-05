import type { MouseEvent } from 'react'

// Put on links to the workspace. index.html reads the note on arrival and shows the opening.
export function markOpening(event: MouseEvent) {
  // A modified click opens another tab, which would get a copy of the note.
  if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
  sessionStorage.setItem('prism-opening', String(Date.now()))
}
