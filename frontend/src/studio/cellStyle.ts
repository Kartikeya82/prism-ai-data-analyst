import type { CSSProperties } from 'react'
import type { CellStyle } from './types'

// A conditional-format style from the backend as CSS: a background (pale, so dark text on it), and a data
// bar as a coloured part of the cell's width.
export function cellStyle(style: CellStyle | undefined): CSSProperties | undefined {
  if (!style) return undefined
  const css: CSSProperties = {}
  if (style.background) {
    css.background = style.background
    css.color = '#14261d'
  }
  if (style.bar !== undefined && style.bar_color) {
    const part = `${(style.bar * 100).toFixed(1)}%`
    css.backgroundImage = `linear-gradient(90deg, ${style.bar_color} ${part}, transparent ${part})`
    css.color = '#14261d'
  }
  return css
}
