import { reactive } from 'vue'
import { persistedRef } from '../utils/storage'
import { uid } from '../utils/format'
import {
  createReport,
  deleteReport,
  getSettings,
  listSchedules,
  resetReport,
  saveSchedules,
  saveSettings,
  updateReport,
} from '../api/reports'
import { formToPayload } from '../api/mappers'
import { clearPreview, reloadCatalog } from './useCatalog'
import { getReport as getCatalogReport } from '../data/reports_catalog'

// Report definitions (custom and edited system ones) live on the server; each change refreshes the catalog.

export async function saveReportForm(form) {
  const baseReport = form.sourceType === 'library' ? getCatalogReport(form.baseReportId) : undefined
  const payload = formToPayload(form, { baseReport })
  const saved = form.id ? await updateReport(form.id, payload) : await createReport(payload)
  clearPreview(form.id || saved?.id)
  await reloadCatalog()
  return saved
}

export async function removeReport(id) {
  await deleteReport(id)
  clearPreview(id)
  await reloadCatalog()
}

export async function restoreReport(id) {
  const restored = await resetReport(id)
  clearPreview(id)
  await reloadCatalog()
  return restored
}

export const schedules = reactive({ items: [], loading: false, loaded: false, error: '' })

export async function loadSchedules({ force = false } = {}) {
  if (schedules.loading || (schedules.loaded && !force)) return
  schedules.loading = true
  schedules.error = ''
  try {
    schedules.items = await listSchedules()
    schedules.loaded = true
  } catch (e) {
    schedules.error = e.message || 'Could not load schedules.'
  } finally {
    schedules.loading = false
  }
}

async function commitSchedules(next) {
  schedules.items = await saveSchedules(next)
}

export const addSchedule = (item) => commitSchedules([{ ...item, id: uid('sc'), active: true }, ...schedules.items])
export const removeSchedule = (id) => commitSchedules(schedules.items.filter((x) => x.id !== id))
export const toggleSchedule = (id) =>
  commitSchedules(schedules.items.map((x) => (x.id === id ? { ...x, active: !x.active } : x)))

// Settings come from the server; the last copy is cached so the top bar doesn't flash defaults.

export const defaultSettings = () => ({
  name: 'Report Center user',
  initials: 'RC',
  email: '',
  role: '',
  language: 'en',
  defaultCategory: 'grievance',
  areaUnit: 'ha',
  currency: 'ETB',
  dateFormat: 'DD MMM YYYY',
  notifyDigest: true,
  notifySla: true,
  notifyDataShare: false,
})

export const settings = persistedRef('oan.settings.cache.v1', defaultSettings())
settings.value = { ...defaultSettings(), ...settings.value }

export const settingsState = reactive({ loading: false, loaded: false, error: '' })

export async function loadSettings() {
  settingsState.loading = true
  settingsState.error = ''
  try {
    settings.value = { ...defaultSettings(), ...(await getSettings()) }
    settingsState.loaded = true
  } catch (e) {
    settingsState.error = e.message || 'Could not load settings.'
  } finally {
    settingsState.loading = false
  }
}

export async function persistSettings(next) {
  const saved = await saveSettings(next)
  settings.value = { ...defaultSettings(), ...next, ...saved }
}

// Map settings are kept in the browser only.

export const mapSettings = persistedRef('oan.map-settings.v1', {
  zone: { metric: 'farmers', palette: 'green', classes: 5, labels: true, codes: false },
  woreda: { metric: 'farmers', palette: 'green', classes: 5, labels: true, codes: false },
})
