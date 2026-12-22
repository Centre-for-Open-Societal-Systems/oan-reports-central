<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import AppBrand from '../components/AppBrand.vue'
import AppIcon from '../components/AppIcon.vue'
import { request, resolveUrl } from '../api/client'
import { loadSession, session } from '../composables/usePreferences'

const route = useRoute()
const providers = ref([])
const state = ref('loading')

const ERRORS = {
  failed: 'Sign-in did not complete. Please try again.',
  token_too_large: 'Your sign-in could not be stored by the browser. Please contact support.',
  unavailable: 'The sign-in service is unavailable right now. Please try again in a few minutes.',
  no_access: 'Your account does not have access to the Report Center.',
  not_available: 'Sign-in is not available for this Report Center.',
}

const error = computed(() => ERRORS[route.query.error] || '')

// Only a path inside this app may be used as the return address.
const returnUrl = computed(() => {
  const r = String(route.query.returnUrl || '/')
  return r.startsWith('/') && !r.startsWith('//') ? r : '/'
})

const loginHref = (p) =>
  resolveUrl(`/api/auth/iam/login?key=${encodeURIComponent(p.key)}&returnUrl=${encodeURIComponent(returnUrl.value)}`)

async function load() {
  state.value = 'loading'
  try {
    await loadSession()
    if (session.user) {
      window.location.replace(returnUrl.value)
      return
    }
    providers.value = await request('GET', '/api/auth/providers')
    state.value = 'ready'
  } catch {
    state.value = 'error'
  }
}

onMounted(load)
</script>

<template>
  <div class="signin">
    <div class="panel card">
      <div class="brand">
        <AppBrand />
      </div>

      <h1 class="title">{{ $tx('Sign in') }}</h1>
      <p class="sub">{{ $tx('Use your OpenAgriNet staff account to continue.') }}</p>

      <p v-if="error" class="err" role="alert"><AppIcon name="info" :size="15" /> {{ $tx(error) }}</p>

      <p v-if="state === 'loading'" class="muted">{{ $tx('Loading sign-in options…') }}</p>
      <div v-else-if="state === 'error'" class="muted">
        {{ $tx('Could not load sign-in options.') }}
        <button class="link" type="button" @click="load">{{ $tx('Try again') }}</button>
      </div>
      <p v-else-if="!providers.length" class="muted">{{ $tx('No sign-in options are configured.') }}</p>
      <div v-else class="providers">
        <a v-for="p in providers" :key="p.key" class="btn btn-primary" :href="loginHref(p)">
          {{ $tx('Continue with {provider}', { provider: p.label || p.name || p.key }) }}
          <AppIcon name="arrow-right" :size="16" />
        </a>
      </div>
    </div>
  </div>
</template>

<style scoped>
.signin {
  min-height: 100vh;
  display: grid;
  place-items: center;
  padding: 24px;
  background: var(--bg);
}

.panel {
  width: 100%;
  max-width: 420px;
  padding: 32px 30px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.brand {
  display: flex;
  align-items: center;
  gap: 11px;
  margin-bottom: 12px;
}

.title {
  font-family: var(--font-display);
  font-size: 24px;
  font-weight: 600;
  margin: 0;
}

.sub,
.muted {
  color: var(--muted);
  font-size: 14px;
  margin: 0;
}

.err {
  display: flex;
  gap: 8px;
  align-items: flex-start;
  margin: 0;
  padding: 10px 12px;
  border-radius: 10px;
  background: var(--danger-50);
  color: var(--danger);
  font-size: 13.5px;
}

.providers {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin-top: 8px;
}

.providers .btn {
  justify-content: space-between;
}

.link {
  background: none;
  border: none;
  padding: 0;
  color: var(--brand-700);
  font: inherit;
  text-decoration: underline;
  cursor: pointer;
}
</style>
