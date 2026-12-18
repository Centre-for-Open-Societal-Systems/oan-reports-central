/**
 * Helpers for working with SpecView specs returned by the API (or built from dynamic rows).
 *
 * Spec kinds
 *  - chart:     { kind:'chart', type:'bar'|'line'|'doughnut', indexAxis?, stacked?, labels, datasets, format?, unit?, colors?, table?, extra? }
 *  - kpis:      { kind:'kpis', items:[{label,value,hint?,delta?,tone?}] }
 *  - table:     { kind:'table', columns, rows }
 *  - gauge:     { kind:'gauge', value, max, label }
 *  - bignumber: { kind:'bignumber', value, label, hint?, table? }
 */
import { fmtValue, human } from './format'
import { tx } from '../i18n'

// Chart colours live in styles/tokens.css (--chart-1 … --chart-8); see utils/theme.js chartPalette().

/** Footer text for a card, e.g. "5 regions". */
export function specCountLabel(spec) {
  if (!spec) return ''
  switch (spec.kind) {
    case 'chart':
      return `${spec.labels?.length || 0} ${tx(spec.unit || 'data points')}`
    case 'kpis':
      return tx('{n} metrics', { n: spec.items?.length || 0 })
    case 'table':
      return tx('{n} rows', { n: spec.rows?.length || 0 })
    case 'gauge':
      return tx('1 score')
    case 'bignumber':
      return tx('1 metric')
    default:
      return ''
  }
}

/** Auto-generate a table from a chart spec (or use its explicit table). */
export function specToTable(spec) {
  if (!spec) return null
  if (spec.kind === 'table') return { columns: spec.columns || [], rows: spec.rows || [] }
  if (spec.table) return spec.table
  if (spec.kind !== 'chart' || !spec.datasets?.length) return null
  const fmt = spec.format === 'percent' || spec.format === 'days' || spec.format === 'area' ? spec.format : 'number'
  return {
    columns: [{ key: '_label', label: tx('Item') }, ...spec.datasets.map((d, i) => ({ key: `d${i}`, label: d.label, format: fmt }))],
    rows: (spec.labels || []).map((label, idx) => {
      const row = { _label: label }
      spec.datasets.forEach((d, i) => (row[`d${i}`] = d.data[idx]))
      return row
    }),
  }
}

/** Quick headline stats for chart specs, shown above the large chart. */
export function specInsights(spec) {
  if (!spec || spec.kind !== 'chart' || !spec.datasets?.length) return []
  const first = spec.datasets[0]
  const data = (first.data || []).map(Number).filter((n) => Number.isFinite(n))
  if (!data.length) return []
  const fmt = spec.format || 'number'
  const sum = data.reduce((s, v) => s + v, 0)
  const avgMode = fmt === 'percent' || fmt === 'days'
  const topIdx = data.indexOf(Math.max(...data))
  return [
    avgMode
      ? { label: `${tx('Average')} · ${tx(first.label)}`, value: fmtValue(sum / data.length, fmt) }
      : { label: `${tx('Total')} · ${tx(first.label)}`, value: fmtValue(sum, fmt) },
    { label: tx('Highest'), value: String(spec.labels?.[topIdx] ?? '—'), hint: fmtValue(data[topIdx], fmt) },
    { label: spec.unit ? tx(human(spec.unit)) : tx('Data points'), value: String(spec.labels?.length || 0) },
  ]
}
