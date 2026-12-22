<script setup>
import { reactive, ref, watch } from 'vue'
import AppIcon from '../components/AppIcon.vue'
import { CATEGORIES } from '../data/reports_catalog'
import { defaultSettings, loadSettings, persistSettings, settings, settingsState } from '../composables/useStores'
import { API_BASE_URL } from '../api/client'
import { showToast } from '../composables/useToast'
import { CALENDARS, THEMES, preferences, savePreferences } from '../composables/usePreferences'
import { LANGUAGES, tx } from '../i18n'

const draft = reactive({ ...settings.value })

const saving = ref(false)

// Pick up server values when they arrive after the page has opened.
watch(settings, (v) => Object.assign(draft, v))

async function commit(message) {
  saving.value = true
  try {
    await persistSettings({ ...draft })
    showToast(message)
  } catch (e) {
    showToast(e.message || 'Could not save settings', 'info')
  } finally {
    saving.value = false
  }
}

const save = () => commit('Settings saved')

function reset() {
  Object.assign(draft, defaultSettings())
  return commit('Settings reset to defaults')
}

async function choose(next) {
  try {
    await savePreferences(next)
    showToast(next.theme ? 'Theme updated' : next.calendar ? 'Calendar updated' : 'Language updated')
  } catch (e) {
    showToast(e.message || tx('Could not save settings'), 'info')
  }
}

const notifications = [
  { key: 'notifyDigest', title: 'Weekly digest', text: 'A summary of key report changes every Monday morning.' },
  { key: 'notifySla', title: 'SLA breach alerts', text: 'Notify me when grievances are at risk of breaching their SLA.' },
  { key: 'notifyDataShare', title: 'Data-sharing exceptions', text: 'Alert me when providers report data-sharing faults.' },
]
</script>

<template>
  <div class="page">
    <header class="page-header">
      <div>
        <h1 class="page-title">{{ $tx('Settings') }}</h1>
        <p class="page-sub">{{ $tx('Your profile, display preferences and notifications. Saved to the reporting backend.') }}</p>
      </div>
      <div class="row">
        <button class="btn" :disabled="saving" @click="reset">{{ $tx('Reset to defaults') }}</button>
        <button class="btn btn-primary" :disabled="saving" @click="save">
          <AppIcon name="check" :size="16" :stroke="2.4" /> {{ saving ? $tx('Saving…') : $tx('Save changes') }}
        </button>
      </div>
    </header>

    <p v-if="settingsState.error" class="load-err" role="alert">
      {{ $tx('Could not load saved settings ({error}). Showing defaults.', { error: settingsState.error }) }}
      <button class="link" @click="loadSettings">{{ $tx('Retry') }}</button>
    </p>

    <div class="stack">
      <section class="card sec">
        <div class="side">
          <h2 class="card-title">{{ $tx('Profile') }}</h2>
          <p class="card-sub">{{ $tx('Shown in the top bar and on scheduled report emails.') }}</p>
        </div>
        <div class="body two">
          <div class="field">
            <label for="st-name">{{ $tx('Display name') }}</label>
            <input id="st-name" v-model="draft.name" class="input" />
          </div>
          <div class="field">
            <label for="st-initials">{{ $tx('Avatar initials') }}</label>
            <input id="st-initials" v-model="draft.initials" class="input" maxlength="2" />
          </div>
          <div class="field">
            <label for="st-email">{{ $tx('Email') }}</label>
            <input id="st-email" v-model="draft.email" type="email" class="input" />
          </div>
          <div class="field full">
            <label for="st-role">{{ $tx('Role') }}</label>
            <input id="st-role" v-model="draft.role" class="input" />
          </div>
        </div>
      </section>

      <section class="card sec">
        <div class="side">
          <h2 class="card-title">{{ $tx('Appearance, language & calendar') }}</h2>
          <p class="card-sub">{{ $tx('Saved to your account and applied each time you sign in.') }}</p>
        </div>
        <div class="body">
          <div class="field">
            <span id="st-theme" class="field-label">{{ $tx('Theme') }}</span>
            <div class="themes" role="radiogroup" aria-labelledby="st-theme">
              <button
                v-for="th in THEMES"
                :key="th.id"
                type="button"
                class="theme"
                :class="{ on: preferences.theme === th.id }"
                role="radio"
                :aria-checked="preferences.theme === th.id"
                @click="choose({ theme: th.id })"
              >
                <span class="sw" :data-theme="th.id" aria-hidden="true"><i /><i /><i /><i /></span>
                <span class="th-name">{{ $t(th.labelKey) }}</span>
                <AppIcon v-if="preferences.theme === th.id" name="check" :size="15" :stroke="2.4" class="th-check" />
              </button>
            </div>
          </div>
          <div class="field">
            <span id="st-lang" class="field-label">{{ $tx('Language') }}</span>
            <div class="segmented lang" role="radiogroup" aria-labelledby="st-lang">
              <button
                v-for="l in LANGUAGES"
                :key="l.id"
                type="button"
                role="radio"
                :class="{ active: preferences.language === l.id }"
                :aria-checked="preferences.language === l.id"
                :lang="l.id"
                @click="choose({ language: l.id })"
              >
                {{ l.label }}
              </button>
            </div>
          </div>
          <div class="field">
            <span id="st-cal" class="field-label">{{ $tx('Calendar') }}</span>
            <div class="segmented lang" role="radiogroup" aria-labelledby="st-cal">
              <button
                v-for="c in CALENDARS"
                :key="c.id"
                type="button"
                role="radio"
                :class="{ active: preferences.calendar === c.id }"
                :aria-checked="preferences.calendar === c.id"
                @click="choose({ calendar: c.id })"
              >
                {{ $tx(c.label) }}
              </button>
            </div>
          </div>
        </div>
      </section>

      <section class="card sec">
        <div class="side">
          <h2 class="card-title">{{ $tx('Preferences') }}</h2>
          <p class="card-sub">{{ $tx('Defaults used across the Report Center.') }}</p>
        </div>
        <div class="body two">
          <div class="field">
            <label for="st-cat">{{ $tx('Default library category') }}</label>
            <select id="st-cat" v-model="draft.defaultCategory" class="select">
              <option v-for="c in CATEGORIES" :key="c.id" :value="c.id">{{ $tx(c.label) }}</option>
            </select>
          </div>
          <div class="field">
            <label for="st-area">{{ $tx('Area unit') }}</label>
            <select id="st-area" v-model="draft.areaUnit" class="select">
              <option value="ha">{{ $tx('Hectares') }}</option>
              <option value="timad">{{ $tx('Timad') }}</option>
            </select>
          </div>
          <div class="field">
            <label for="st-cur">{{ $tx('Currency') }}</label>
            <select id="st-cur" v-model="draft.currency" class="select">
              <option>ETB</option>
              <option>USD</option>
            </select>
          </div>
          <div class="field">
            <label for="st-date">{{ $tx('Date format') }}</label>
            <select id="st-date" v-model="draft.dateFormat" class="select">
              <option>DD MMM YYYY</option>
              <option>YYYY-MM-DD</option>
              <option>MM/DD/YYYY</option>
            </select>
          </div>
        </div>
      </section>

      <section class="card sec">
        <div class="side">
          <h2 class="card-title">{{ $tx('Notifications') }}</h2>
          <p class="card-sub">{{ $tx('Choose which alerts reach your inbox.') }}</p>
        </div>
        <div class="body">
          <div v-for="n in notifications" :key="n.key" class="toggle-row">
            <div>
              <strong>{{ $tx(n.title) }}</strong>
              <p class="card-sub">{{ $tx(n.text) }}</p>
            </div>
            <button
              class="switch"
              :class="{ on: draft[n.key] }"
              role="switch"
              :aria-checked="draft[n.key]"
              :aria-label="$tx(n.title)"
              @click="draft[n.key] = !draft[n.key]"
            />
          </div>
        </div>
      </section>

      <section class="card sec">
        <div class="side">
          <h2 class="card-title">{{ $tx('Data source') }}</h2>
          <p class="card-sub">{{ $tx('Every report is rendered from live data served by the reporting API.') }}</p>
        </div>
        <div class="body">
          <div class="field">
            <label for="st-api">{{ $tx('API base URL') }}</label>
            <input id="st-api" :value="API_BASE_URL || '(same origin — /api)'" class="input" readonly />
            <span class="hint">
              Set <code>VITE_API_BASE_URL</code> in <code>.env</code> to change it. In dev, <code>/api</code> is proxied to
              <code>http://127.0.0.1:8000</code> by Vite.
            </span>
          </div>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.load-err {
  margin-bottom: 16px;
  padding: 10px 14px;
  border-radius: 10px;
  background: var(--warn-50);
  color: var(--warn);
  font-size: 13.5px;
}

.stack {
  display: flex;
  flex-direction: column;
  gap: 18px;
  max-width: 980px;
}

.sec {
  display: grid;
  grid-template-columns: 240px minmax(0, 1fr);
  gap: 28px;
  padding: 22px 24px;
}

.side {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.body {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.body.two {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
}

.full {
  grid-column: 1 / -1;
}

.field-label {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-2);
}

.themes {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
}

.theme {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  border: 1px solid var(--border);
  border-radius: 10px;
  background: var(--surface);
  color: var(--text);
  font: inherit;
  font-size: 13.5px;
  font-weight: 600;
  text-align: left;
  cursor: pointer;
}

.theme:hover {
  background: var(--surface-hover);
}

.theme.on {
  border-color: var(--brand-600);
  box-shadow: 0 0 0 1px var(--brand-600);
}

.sw {
  display: inline-flex;
  flex: none;
  border-radius: 6px;
  overflow: hidden;
  border: 1px solid var(--border-soft);
}

.sw i {
  width: 10px;
  height: 22px;
}

.sw i:nth-child(1) {
  background: var(--brand-700);
}
.sw i:nth-child(2) {
  background: var(--chart-1);
}
.sw i:nth-child(3) {
  background: var(--chart-2);
}
.sw i:nth-child(4) {
  background: var(--highlight-500);
}

.lang {
  align-self: flex-start;
}

.th-name {
  flex: 1;
  min-width: 0;
}

.th-check {
  color: var(--brand-600);
}

.toggle-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 18px;
  padding-bottom: 14px;
  border-bottom: 1px solid var(--border-soft);
}

.toggle-row:last-child {
  border-bottom: none;
  padding-bottom: 0;
}

code {
  font-family: ui-monospace, Menlo, Consolas, monospace;
  font-size: 12px;
  background: var(--border-soft);
  padding: 1px 6px;
  border-radius: 5px;
}

@media (max-width: 800px) {
  .sec {
    grid-template-columns: 1fr;
    gap: 16px;
  }
  .body.two,
  .themes {
    grid-template-columns: 1fr;
  }
}
</style>
