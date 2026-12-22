import { ref } from 'vue'

/**
 * Colour tokens for JS (Chart.js, canvas, inline styles).
 * Values live only in src/styles/tokens.css; this reads them at runtime so a
 * theme switch (data-theme on <html>) changes charts too.
 */

/** Bumped whenever the active theme changes; read it inside a computed to re-render. */
export const themeVersion = ref(0)

export function notifyThemeChanged() {
  themeVersion.value++
}

/** Current value of a CSS custom property on <html>, e.g. cssVar('--chart-1'). */
export function cssVar(name) {
  if (typeof document === 'undefined') return ''
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim()
}

const vars = (names) => names.map(cssVar)

/** Main chart series palette, in order. */
export const chartPalette = () =>
  vars(['--chart-1', '--chart-2', '--chart-3', '--chart-4', '--chart-5', '--chart-6', '--chart-7', '--chart-8'])

/** Parses '#rgb', '#rrggbb' or 'rgb(r, g, b)' into [r, g, b]. */
export function toRgb(color) {
  const c = String(color).trim()
  if (c.startsWith('#')) {
    let h = c.slice(1)
    if (h.length === 3) h = [...h].map((x) => x + x).join('')
    const n = parseInt(h.slice(0, 6), 16)
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255]
  }
  const m = c.match(/rgba?\(([^)]+)\)/)
  if (m) return m[1].split(',').slice(0, 3).map((x) => Math.round(parseFloat(x)))
  return [0, 0, 0]
}

/** A token colour with an alpha, e.g. withAlpha(cssVar('--chart-1'), 0.12). */
export function withAlpha(color, a) {
  const [r, g, b] = toRgb(color)
  return `rgba(${r}, ${g}, ${b}, ${a})`
}

/**
 * Accepts a token reference ('--series-1') or a literal colour from an API
 * payload, and returns a colour Chart.js can draw. Empty in, empty out.
 */
export function resolveColor(c) {
  if (!c) return c
  return String(c).startsWith('--') ? cssVar(c) : c
}
