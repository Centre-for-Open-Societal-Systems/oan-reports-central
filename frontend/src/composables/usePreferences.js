import { reactive } from 'vue'
import { request } from '../api/client'
import { setLocale } from '../i18n'
import { persistedRef } from '../utils/storage'
import { cssVar, notifyThemeChanged } from '../utils/theme'

/**
 * Theme, language and calendar. Per user (saved in the API) when sign-in is on; otherwise per browser.
 * The last-used values are cached in localStorage and applied before the app mounts,
 * so a signed-in user does not see the default theme flash.
 */

export const THEMES = [
  { id: 'ati', labelKey: 'theme.ati' },
  { id: 'harvest-light', labelKey: 'theme.harvest_light' },
  { id: 'blue-nile', labelKey: 'theme.blue_nile' },
]
export const CALENDARS = [
  { id: 'ethiopian', label: 'Ethiopian' },
  { id: 'gregorian', label: 'Gregorian' },
]
const DEFAULT_PREFERENCES = { theme: 'ati', language: 'en', calendar: 'ethiopian' }

const known = (list, id, fallback) => (list.some((x) => x.id === id) ? id : fallback)

export const preferences = persistedRef('oan.preferences.v1', { ...DEFAULT_PREFERENCES })

export const session = reactive({ loaded: false, enabled: false, user: null, error: '', hidden: ['custom', 'schedule'] })

export function applyPreferences(p = preferences.value) {
  const theme = known(THEMES, p.theme, DEFAULT_PREFERENCES.theme)
  const root = document.documentElement
  root.dataset.theme = theme
  setLocale(p.language)
  notifyThemeChanged()
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', cssVar('--brand-600'))
}

let sessionPromise = null

/** Loads the sign-in session once (and the user's saved preferences). Safe to call repeatedly. */
export function loadSession() {
  sessionPromise ||= (async () => {
    try {
      const s = await request('GET', '/api/auth/session')
      session.enabled = !!s.enabled
      session.user = s.user || null
      session.error = s.error || ''
      session.hidden = s.hidden ?? session.hidden
      if (session.user) {
        const saved = await request('GET', '/api/me/preferences')
        preferences.value = { ...DEFAULT_PREFERENCES, ...saved }
        applyPreferences()
      }
    } catch (e) {
      // API down or an older backend without /auth: carry on without sign-in.
      session.enabled = false
      session.error = e.status === 503 ? 'unavailable' : ''
    } finally {
      session.loaded = true
    }
    return session
  })()
  return sessionPromise
}

/** Applies at once; persists for the signed-in user. */
export async function savePreferences(next) {
  preferences.value = { ...preferences.value, ...next }
  applyPreferences()
  if (session.user) {
    const saved = await request('PUT', '/api/me/preferences', { body: next })
    preferences.value = { ...DEFAULT_PREFERENCES, ...saved }
  }
}

export async function signOut() {
  let res = null
  try {
    res = await request('POST', '/api/auth/logout')
  } catch {
    /* best effort: the local cookie is cleared server-side either way */
  }
  session.user = null
  if (res?.logout_url) window.location.assign(res.logout_url)
  else window.location.assign('/signin')
}
