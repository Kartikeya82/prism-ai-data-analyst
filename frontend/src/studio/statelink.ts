import { compact } from './interactions'
import type { StudioState } from './types'

// The whole dashboard state as one piece of text, so a view can be kept in the address bar (and, later,
// shared as a link). It holds only filter values and selections, never data.

export function encodeState(state: StudioState): string {
  const bytes = new TextEncoder().encode(JSON.stringify(compact(state)))
  return btoa(String.fromCharCode(...bytes)).replaceAll('+', '-').replaceAll('/', '_').replace(/=+$/, '')
}

export function decodeState(text: string): StudioState | null {
  try {
    const bin = atob(text.replaceAll('-', '+').replaceAll('_', '/'))
    const raw = JSON.parse(new TextDecoder().decode(Uint8Array.from(bin, (c) => c.charCodeAt(0))))
    if (typeof raw !== 'object' || raw === null || Array.isArray(raw)) return null
    const { filters = {}, selections = {}, grain } = raw
    if (typeof filters !== 'object' || typeof selections !== 'object') return null
    return { filters, selections, ...(typeof grain === 'string' ? { grain } : {}) }
  } catch {
    return null
  }
}
