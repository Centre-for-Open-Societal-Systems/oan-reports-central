import { formatDate } from './calendar'
import { preferences } from '../composables/usePreferences'

const nf = new Intl.NumberFormat('en-US')
const nf1 = new Intl.NumberFormat('en-US', { maximumFractionDigits: 1 })
const compact = new Intl.NumberFormat('en-US', { notation: 'compact', maximumFractionDigits: 1 })

// A2C counts an application as "approved" only once its loan is disbursed; say so.
const FIELD_LABELS = {
  loans_approved: 'Loans Disbursed',
  loan_value_approved: 'Loan Value Disbursed',
  approved_value: 'Disbursed Value',
}

export function human(s) {
  if (s == null) return ''
  if (FIELD_LABELS[s]) return FIELD_LABELS[s]
  return String(s)
    .replace(/_/g, ' ')
    .toLowerCase()
    .replace(/\b\w/g, (c) => c.toUpperCase())
}

export function fmtNumber(v) {
  if (v == null || Number.isNaN(Number(v))) return '—'
  return nf.format(Math.round(Number(v) * 100) / 100)
}

export function fmtValue(v, format = 'number') {
  if (v == null || v === '') return '—'
  switch (format) {
    case 'compact':
      return Number.isNaN(Number(v)) ? '—' : compact.format(Number(v))
    case 'currency': {
      const n = Number(v)
      return `ETB ${Math.abs(n) >= 1e6 ? compact.format(n) : nf.format(n)}`
    }
    case 'percent':
      return `${nf1.format(Number(v))}%`
    case 'days':
      return `${nf1.format(Number(v))} d`
    case 'area':
      return `${nf.format(Math.round(Number(v)))} ha`
    case 'date':
    case 'datetime': {
      if (Number.isNaN(new Date(v).getTime())) return String(v)
      const { calendar, language } = preferences.value
      return formatDate(new Date(v).toISOString(), { calendar, lang: language, time: format === 'datetime' })
    }
    case 'text':
      return String(v)
    default:
      return fmtNumber(v)
  }
}

/** Short axis-tick formatter. */
export function fmtTick(v, format = 'number') {
  switch (format) {
    case 'percent':
      return `${v}%`
    case 'days':
      return `${v}d`
    case 'currency':
      return compact.format(v)
    default:
      return Math.abs(v) >= 10000 ? compact.format(v) : nf.format(v)
  }
}

export function uid(prefix = 'id') {
  return `${prefix}-${Math.random().toString(36).slice(2, 8)}${Date.now().toString(36).slice(-3)}`
}
