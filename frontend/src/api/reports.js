import { api } from './client'
import { mapKeys, normalizeReportData, toCamel, toSnake } from './mappers'
import { preferences } from '../composables/usePreferences'

const enc = encodeURIComponent

export const listReports = ({ category, q, includeInactive } = {}) =>
  api.get('/api/reports', { query: { category, q, include_inactive: includeInactive ? 'true' : undefined } })

export const getReport = (id) => api.get(`/api/reports/${enc(id)}`)

export async function getReportData(id, params = {}, { signal } = {}) {
  const { calendar, language } = preferences.value
  const raw = await api.get(`/api/reports/${enc(id)}/data`, { query: { ...params, calendar }, signal })
  return normalizeReportData(raw, { calendar, lang: language })
}

export const createReport = (payload) => api.post('/api/reports', payload)
export const updateReport = (id, payload) => api.patch(`/api/reports/${enc(id)}`, payload)
export const deleteReport = (id) => api.delete(`/api/reports/${enc(id)}`)
/** Restore a system report's shipped definition. */
export const resetReport = (id) => api.post(`/api/reports/${enc(id)}/reset`)

export const listCategories = () => api.get('/api/categories')
export const getCategorySummary = (id) => api.get(`/api/categories/${enc(id)}/summary`)

export const listSchedules = async () => (await api.get('/api/schedules')).map((s) => mapKeys(s, toCamel))
/** Replaces the whole list. */
export const saveSchedules = async (list) =>
  (await api.put('/api/schedules', list.map((s) => mapKeys(s, toSnake)))).map((s) => mapKeys(s, toCamel))

/** The `ui` part of the settings bundle; map settings stay browser-local. */
export const getSettings = async () => (await api.get('/api/settings')).ui
export const saveSettings = async (ui) => (await api.put('/api/settings', { ui })).ui
