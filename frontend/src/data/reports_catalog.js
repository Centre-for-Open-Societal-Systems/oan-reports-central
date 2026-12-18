// Category labels, icons and dashboard links. Reports and KPIs come from the API (useCatalog.js).
import { apiCategories, categorySummaries, reports } from '../composables/useCatalog'

const REGISTRIES_URL = import.meta.env.VITE_REGISTRIES_DASHBOARD_URL || 'https://openagrinet.global/'
const A2C_URL = import.meta.env.VITE_A2C_DASHBOARD_URL || 'https://openagrinet.global/'

export const DEFAULT_CATEGORY = 'grievance'

export const CATEGORIES = [
  {
    id: 'access-to-credit',
    label: 'Access to Credit',
    icon: 'landmark',
    dashboardUrl: A2C_URL,
    description: 'Credit providers, consent, loan applications and data-sharing health for the A2C programme.',
  },
  {
    id: 'farmer-registry',
    label: 'Farmer Registry',
    icon: 'users',
    dashboardUrl: REGISTRIES_URL,
    description: 'Who is registered, where they farm and how complete the registry is.',
  },
  {
    id: 'livestock',
    label: 'Livestock',
    icon: 'paw',
    dashboardUrl: REGISTRIES_URL,
    description: 'Holdings, herd composition, health and vaccination coverage.',
  },
  {
    id: 'crop-sown',
    label: 'Crop Sown',
    icon: 'wheat',
    dashboardUrl: REGISTRIES_URL,
    description: 'Area sown by crop, season and location.',
  },
  {
    id: 'grievance',
    label: 'Grievance',
    icon: 'message-alert',
    dashboardUrl: A2C_URL,
    description: 'Volume, timeliness and performance of farmer grievance handling.',
  },
  {
    id: 'da-field-work',
    label: 'DA Field Work',
    icon: 'map-pin',
    description: 'Farm visits planned, completed and missed by development agents.',
  },
  {
    id: 'messaging',
    label: 'Messaging',
    icon: 'mail',
    description: 'SMS and Telegram messages sent by OAN services, delivery and failures.',
  },
  {
    id: 'partner-management',
    label: 'Partner Management',
    icon: 'user',
    description: 'Partners registered on the DPI commons and their status.',
  },
  {
    id: 'consent',
    label: 'Consent',
    icon: 'check',
    description: 'Data-access decisions and assisted consent verification.',
  },
  {
    id: 'sandbox',
    label: 'Sandbox',
    icon: 'dashboard',
    description: 'Sandbox participants, API traffic and API health.',
  },
]

export const REPORTS = reports

export const getCategory = (id) => {
  const known = CATEGORIES.find((c) => c.id === id)
  if (known) return known
  const remote = apiCategories.value.find((c) => c.id === id)
  return remote ? { icon: 'library', dashboardUrl: A2C_URL, ...remote } : undefined
}

export const isKnownCategory = (id) => CATEGORIES.some((c) => c.id === id)

export const getReport = (id) => REPORTS.find((x) => x.id === id)
export const reportsByCategory = (id) => REPORTS.filter((x) => x.category === id)

export const categoryCount = (id) => reportsByCategory(id).length

export const tagsForCategory = (id) => [...new Set(reportsByCategory(id).map((r) => r.tag).filter(Boolean))]

export function searchReports(query) {
  const q = String(query || '').trim().toLowerCase()
  if (!q) return []
  return REPORTS.filter((rep) => {
    const cat = getCategory(rep.category)
    return [rep.title, rep.tag, cat?.label, rep.description].some((s) => s?.toLowerCase().includes(q))
  })
}

export const getCategoryKpis = (id) => categorySummaries[id]?.kpis || []
export const getCategorySummaryState = (id) => categorySummaries[id] || { status: 'idle', kpis: [], error: '' }
