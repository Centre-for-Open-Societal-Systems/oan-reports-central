// The API speaks snake_case; the builder works on a camelCase form model.
import { createWidget } from '../utils/dynamicData'
import { formatDate, isDateText } from '../utils/calendar'

export const toSnake = (key) => key.replace(/[A-Z]/g, (c) => `_${c.toLowerCase()}`)
export const toCamel = (key) => key.replace(/_([a-z])/g, (_, c) => c.toUpperCase())

export const mapKeys = (obj, fn) => Object.fromEntries(Object.entries(obj).map(([k, v]) => [fn(k), v]))

function widgetFromApi(w) {
  return {
    ...createWidget({
      id: w.id || undefined,
      type: w.type || 'chart',
      chartType: w.chart_type || 'bar',
      title: w.title || '',
      labelField: w.label_field || '',
      valueFields: [...(w.value_fields || [])],
      kpiFields: [...(w.kpi_fields || [])],
      columnFields: [...(w.column_fields || [])],
      valueField: w.value_field || '',
      sort: w.sort || 'none',
      limit: Number(w.limit) || 0,
      stacked: !!w.stacked,
    }),
    // Keys the builder doesn't edit survive a save untouched.
    _raw: w,
  }
}

function widgetToApi({ _raw, ...w }) {
  return {
    ..._raw,
    id: w.id,
    type: w.type,
    chart_type: w.chartType,
    title: w.title,
    label_field: w.labelField,
    value_fields: w.valueFields,
    kpi_fields: w.kpiFields,
    column_fields: w.columnFields,
    value_field: w.valueField,
    sort: w.sort,
    limit: w.limit,
    stacked: w.stacked,
  }
}

/** library | api | json. System reports ('upstream') count as API sources. */
export function reportSourceKind(r) {
  if (['library', 'api', 'json'].includes(r.source_type)) return r.source_type
  return r.api_endpoint ? 'api' : 'library'
}

/** API report -> builder form model. */
export function reportToForm(r) {
  const sourceType = reportSourceKind(r)
  const mapping = r.field_mapping || {}
  return {
    id: r.id,
    name: r.title || '',
    description: r.description || '',
    category: r.category || '',
    tag: r.tag || '',
    frequency: r.frequency || '',
    isSystem: !!r.is_system,
    sourceType,
    rawSourceType: r.source_type || '',
    chartKeys: [...(r.chart_keys || [])],
    upstreamService: r.upstream_service || '',
    originalEndpoint: r.api_endpoint || '',
    baseReportId: mapping.base_report_id || (sourceType === 'library' ? r.id : ''),
    apiEndpoint: r.api_endpoint || '',
    apiMethod: r.api_method || 'GET',
    sampleJson: mapping.sample_json || '',
    dataPath: r.data_path || '',
    widgets: (r.widgets || []).map(widgetFromApi),
  }
}

/** Last path segment of an endpoint: `/api/v1/charts/grvByCategory?x=1` -> `grvByCategory`. */
function chartKeyFromEndpoint(endpoint) {
  return endpoint.split('?')[0].replace(/\/+$/, '').split('/').pop() || ''
}

/**
 * Builder form model -> POST/PATCH payload. A "Library dataset" report reuses `baseReport`'s
 * upstream chart, and its chart widgets fall back to that report's field mapping.
 */
export function formToPayload(form, { baseReport } = {}) {
  const kind = form.sourceType
  const keepRaw = form.rawSourceType && reportSourceKind({ source_type: form.rawSourceType, api_endpoint: form.apiEndpoint }) === kind
  const payload = {
    title: form.name.trim(),
    description: form.description || '',
    category: form.category,
    source_type: keepRaw ? form.rawSourceType : kind,
    widgets: form.widgets.map(widgetToApi),
  }
  if (form.tag) payload.tag = form.tag
  if (form.frequency) payload.frequency = form.frequency

  if (kind === 'library') {
    if (!baseReport) return payload
    const baseChart = baseReport.widgets.find((w) => w.type === 'chart')
    return Object.assign(payload, {
      chart_keys: baseReport.chart_keys,
      upstream_service: baseReport.upstream_service,
      api_endpoint: baseReport.api_endpoint,
      api_method: baseReport.api_method,
      data_path: baseReport.data_path,
      field_mapping: { ...baseReport.field_mapping, base_report_id: baseReport.id },
      widgets: payload.widgets.map((w) =>
        w.type === 'chart' && baseChart
          ? {
              ...w,
              label_field: w.label_field || baseChart.label_field,
              value_fields: w.value_fields.length ? w.value_fields : baseChart.value_fields,
            }
          : w,
      ),
    })
  }

  Object.assign(payload, {
    data_path: form.dataPath || 'data',
    api_method: form.apiMethod || 'GET',
    api_endpoint: form.apiEndpoint.trim(),
    upstream_service: form.upstreamService || '',
  })
  if (kind === 'json') {
    payload.field_mapping = { sample_json: form.sampleJson }
    return payload
  }

  // The backend renders a report from its `chart_keys`; derive one when the endpoint changes.
  const endpointChanged = form.apiEndpoint.trim() !== form.originalEndpoint
  const derived = chartKeyFromEndpoint(form.apiEndpoint)
  if (form.chartKeys.length && !endpointChanged) payload.chart_keys = form.chartKeys
  else if (derived) payload.chart_keys = [derived]
  return payload
}

// Dates in a spec (chart labels, table cells) in the user's calendar. Month buckets can't change
// calendar, so `mismatch` is set when the upstream grouped by the other calendar's months.
function localizeSpec(spec, opts, flags) {
  if (!spec) return spec
  const show = (v) => {
    if (!isDateText(v)) return v
    if (/^\d{4}-\d{2}$/.test(v) && opts.source !== opts.calendar) flags.mismatch = true
    return formatDate(v, { ...opts, time: true })
  }
  const out = { ...spec }
  if (Array.isArray(spec.labels)) out.labels = spec.labels.map(show)
  if (Array.isArray(spec.rows)) out.rows = spec.rows.map((r) => Object.fromEntries(Object.entries(r).map(([k, v]) => [k, show(v)])))
  if (spec.table) out.table = localizeSpec(spec.table, opts, flags)
  return out
}

export function normalizeReportData(raw, { calendar = 'ethiopian', lang = 'en' } = {}) {
  const u = raw.upstream || {}
  const flags = { mismatch: false }
  const opts = { source: raw.calendar || 'gregorian', calendar, lang }
  return {
    report: raw.report,
    widgets: raw.widgets.map((w) => ({
      widget: { id: w.id, title: w.title || '', type: w.type, chartType: w.chart_type },
      spec: localizeSpec(w.spec, opts, flags),
    })),
    meta: {
      upstream: { ...u, ok: u.upstream_ok ?? true, error: u.errors?.join('; ') || '' },
      asOf: raw.as_of,
      monthsCalendar: flags.mismatch ? opts.source : null,
    },
  }
}
