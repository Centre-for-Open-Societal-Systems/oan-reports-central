import { ref } from 'vue'
import en from './en.json'
import am from './am.json'

/**
 * Minimal i18n: flat key -> string catalogues in src/i18n/<lang>.json.
 * Keys follow the Report Center translation sheet (ui.*, report.*, …);
 * `npm run i18n:check` lists texts that have no Amharic yet.
 *
 *   template:  {{ $tx('Save changes') }}    script:  tx('{n} reports', { n: 3 })
 *   by key:    {{ $t('theme.ati') }}
 *
 * A key missing in the active language falls back to English, then to the key itself.
 */
export const LANGUAGES = [
  { id: 'en', label: 'English' },
  { id: 'am', label: 'አማርኛ (Amharic)' },
]

const messages = { en, am }

export const locale = ref('en')

export function setLocale(id) {
  locale.value = messages[id] ? id : 'en'
  if (typeof document !== 'undefined') document.documentElement.lang = locale.value
}

export function t(key, params) {
  const s = messages[locale.value]?.[key] ?? en[key] ?? key
  if (!params) return s
  return s.replace(/\{(\w+)\}/g, (m, k) => (params[k] != null ? String(params[k]) : m))
}

/**
 * The sheet's key for an English UI text: `ui.` + snake_case of the text,
 * e.g. "Couldn't Load Data" -> "ui.couldn_t_load_data", "Show {n} rows" -> "ui.show_n_rows".
 */
function keyFor(text) {
  return 'ui.' + String(text).toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/_+/g, '_').replace(/^_|_$/g, '')
}

/**
 * Translate by English text: the English is shown as is (with {params} filled) until the
 * active language has a translation for keyFor(text). Used for UI copy and API labels.
 */
export function tx(text, params) {
  if (text === null || text === undefined || text === '') return text
  const s = locale.value === 'en' ? String(text) : messages[locale.value]?.[keyFor(text)] ?? String(text)
  if (!params) return s
  return s.replace(/\{(\w+)\}/g, (m, k) => (params[k] != null ? String(params[k]) : m))
}

export const i18n = {
  install(app) {
    app.config.globalProperties.$t = t
    app.config.globalProperties.$tx = tx
  },
}
