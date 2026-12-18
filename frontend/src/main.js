import { createApp } from 'vue'
import './style.css'
import App from './App.vue'
import router from './router'
import { i18n } from './i18n'
import { applyPreferences } from './composables/usePreferences'

// Last-used theme and language, before first paint; the signed-in user's saved values follow.
applyPreferences()

createApp(App).use(i18n).use(router).mount('#app')
