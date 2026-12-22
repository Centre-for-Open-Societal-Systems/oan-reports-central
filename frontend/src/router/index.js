import { createRouter, createWebHistory } from 'vue-router'
import { isKnownCategory } from '../data/reports_catalog'
import { t } from '../i18n'
import { loadSession, session } from '../composables/usePreferences'

const routes = [
  {
    path: '/',
    name: 'library-home',
    component: () => import('../views/ReportLibrary.vue'),
    meta: { title: 'ui.report_library', section: 'library' },
  },
  {
    path: '/library/:category',
    name: 'library-category',
    component: () => import('../views/ReportLibrary.vue'),
    meta: { title: 'ui.report_library', section: 'library' },
    beforeEnter: (to) => (isKnownCategory(to.params.category) ? true : { name: 'library-home' }),
  },
  {
    path: '/reports/:reportId',
    name: 'report-detail',
    component: () => import('../views/ReportDetail.vue'),
    meta: { title: 'ui.report', section: 'library' },
  },
  {
    path: '/custom',
    name: 'custom-reports',
    component: () => import('../views/CustomReports.vue'),
    meta: { title: 'ui.custom_reports', section: 'custom' },
  },
  {
    path: '/custom/new',
    name: 'custom-new',
    component: () => import('../views/CustomReportBuilder.vue'),
    meta: { title: 'ui.new_custom_report', section: 'custom' },
  },
  {
    path: '/custom/map-zone',
    name: 'map-zone',
    component: () => import('../views/MapSettings.vue'),
    props: { level: 'zone' },
    meta: { title: 'ui.map_settings_zone', section: 'custom' },
  },
  {
    path: '/custom/map-woreda',
    name: 'map-woreda',
    component: () => import('../views/MapSettings.vue'),
    props: { level: 'woreda' },
    meta: { title: 'ui.map_settings_woreda', section: 'custom' },
  },
  {
    path: '/schedule',
    name: 'schedule',
    component: () => import('../views/ScheduleView.vue'),
    meta: { title: 'ui.schedule', section: 'schedule' },
  },
  {
    path: '/settings',
    name: 'settings',
    component: () => import('../views/SettingsView.vue'),
    meta: { title: 'ui.settings', section: 'settings' },
  },
  {
    path: '/signin',
    name: 'signin',
    component: () => import('../views/SignIn.vue'),
    meta: { title: 'ui.sign_in', public: true, bare: true },
  },
  { path: '/:pathMatch(.*)*', redirect: { name: 'library-home' } },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior: () => ({ top: 0 }),
})

// With sign-in on, every page except /signin needs a session.
router.beforeEach(async (to) => {
  if (to.meta.public) return true
  await loadSession()
  if (session.hidden.includes(to.meta.section)) return { name: 'library-home' }
  if (session.enabled && !session.user) {
    return { name: 'signin', query: { returnUrl: to.fullPath, ...(session.error ? { error: session.error } : {}) } }
  }
  return true
})

router.afterEach((to) => {
  document.title = `${to.meta.title ? t(to.meta.title) + ' · ' : ''}${t('ui.ethiopia')} OpenAgriNet — ${t('ui.report_center')}`
})

export default router
