<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AppIcon from '../components/AppIcon.vue'
import CategoryTabs from '../components/CategoryTabs.vue'
import FilterChips from '../components/FilterChips.vue'
import KpiCard from '../components/KpiCard.vue'
import ReportCard from '../components/ReportCard.vue'
import StatePanel from '../components/StatePanel.vue'
import {
  DEFAULT_CATEGORY,
  REPORTS,
  getCategory,
  getCategoryKpis,
  getCategorySummaryState,
  isKnownCategory,
  reportsByCategory,
  searchReports,
  tagsForCategory,
} from '../data/reports_catalog'
import { catalogState, loadCatalog, loadCategorySummary } from '../composables/useCatalog'
import { persistedRef } from '../utils/storage'
import { settings } from '../composables/useStores'
import { session } from '../composables/usePreferences'

const route = useRoute()
const router = useRouter()

const categoryId = computed(() => {
  if (route.params.category) return route.params.category
  const pref = settings.value.defaultCategory
  return isKnownCategory(pref) ? pref : DEFAULT_CATEGORY
})
const category = computed(() => getCategory(categoryId.value))
const query = computed(() => String(route.query.q || '').trim())
const searching = computed(() => query.value.length > 0)

const view = persistedRef('oan.library.view', 'grid')
const activeTag = ref('all')
watch(categoryId, () => (activeTag.value = 'all'))

const categoryReports = computed(() => reportsByCategory(categoryId.value))
const chips = computed(() => [
  { id: 'all', label: 'All', count: categoryReports.value.length },
  ...tagsForCategory(categoryId.value).map((t) => ({
    id: t,
    label: t,
    count: categoryReports.value.filter((r) => r.tag === t).length,
  })),
])

const reports = computed(() => {
  if (searching.value) return searchReports(query.value)
  return activeTag.value === 'all' ? categoryReports.value : categoryReports.value.filter((r) => r.tag === activeTag.value)
})


const catalogLoading = computed(() => catalogState.loading && !catalogState.loaded)
const catalogEmpty = computed(() => catalogState.loaded && !REPORTS.length)

watch(categoryId, (id) => loadCategorySummary(id), { immediate: true })
const summary = computed(() => getCategorySummaryState(categoryId.value))
const kpis = computed(() => getCategoryKpis(categoryId.value))

const retryCatalog = () => loadCatalog({ force: true })
const retrySummary = () => loadCategorySummary(categoryId.value, { force: true })

function clearSearch() {
  router.replace({ path: route.path, query: {} })
}
</script>

<template>
  <div class="page">
    <header class="page-header">
      <div>
        <h1 class="page-title">{{ $tx('Report Library') }}</h1>
        <p class="page-sub">
          <template v-if="REPORTS.length">
            {{ $tx(REPORTS.length === 1 ? '{n} report across credit, registries and grievances.' : '{n} reports across credit, registries and grievances.', { n: REPORTS.length }) }}
            {{ $tx('Pick a category, filter, and open any report for the full view.') }}
          </template>
          <template v-else>{{ $tx('Pick a category, filter, and open any report for the full view.') }}</template>
        </p>
      </div>
      <RouterLink v-if="!session.hidden.includes('custom')" to="/custom/new" class="btn btn-primary">
        <AppIcon name="plus" :size="16" :stroke="2.4" /> {{ $tx('New Custom Report') }}
      </RouterLink>
    </header>

    <CategoryTabs :active="searching ? null : categoryId" />

    <StatePanel v-if="catalogLoading" class="top-gap" kind="loading" title="Loading reports…" message="Fetching the report catalog from the API." />
    <StatePanel
      v-else-if="catalogState.error && !catalogState.loaded"
      class="top-gap"
      kind="error"
      title="Could not load reports"
      :message="catalogState.error"
      @retry="retryCatalog"
    />
    <StatePanel
      v-else-if="catalogEmpty"
      class="top-gap"
      kind="empty"
      title="No reports available yet"
      message="The reporting API returned an empty catalog. Once reports are seeded on the backend they will appear here."
    >
      <button class="btn" @click="retryCatalog">{{ $tx('Refresh') }}</button>
    </StatePanel>

    <template v-else>
      <section v-if="searching" class="search-banner card">
        <div class="row">
          <AppIcon name="search" :size="18" class="sb-ic" />
          <div>
            <strong>{{ $tx(reports.length === 1 ? '{n} result' : '{n} results', { n: reports.length }) }}</strong>
            {{ $tx('for “{query}” across all categories', { query }) }}
          </div>
        </div>
        <button class="btn btn-sm" @click="clearSearch"><AppIcon name="x" :size="14" /> {{ $tx('Clear search') }}</button>
      </section>

      <template v-else>
        <section class="kpi-row">
          <template v-if="summary.status === 'loading' && !kpis.length">
            <div v-for="n in 4" :key="n" class="kpi-skel" aria-hidden="true" />
          </template>
          <KpiCard v-for="k in kpis" :key="k.label" v-bind="k" />
          <p v-if="summary.status === 'error'" class="kpi-note">
            {{ $tx('Category summary unavailable:') }} {{ summary.error }}
            <button class="link" @click="retrySummary">{{ $tx('Retry') }}</button>
          </p>
          <p v-else-if="summary.status === 'ready' && !kpis.length" class="kpi-note">{{ $tx('No summary metrics reported for this category yet.') }}</p>
        </section>

        <div class="toolbar-row">
          <p class="cat-desc">{{ $tx(category?.description) }}</p>
          <div v-if="category?.dashboardUrl" class="row row-wrap">
            <a :href="category.dashboardUrl" target="_blank" rel="noopener" class="btn btn-soft">
              {{ $tx('Open Dashboard') }} <AppIcon name="external" :size="15" />
            </a>
          </div>
        </div>
      </template>

      <div class="filter-row">
        <FilterChips v-if="!searching" v-model="activeTag" :chips="chips" />
        <span v-else class="muted-note">{{ $tx('Showing matches from every category') }}</span>
        <div class="segmented" role="group" :aria-label="$tx('Layout')">
          <button :class="{ active: view === 'grid' }" aria-label="Grid view" @click="view = 'grid'">
            <AppIcon name="grid" :size="16" /> {{ $tx('Grid') }}
          </button>
          <button :class="{ active: view === 'list' }" aria-label="List view" @click="view = 'list'">
            <AppIcon name="list" :size="16" /> {{ $tx('List') }}
          </button>
        </div>
      </div>

      <section v-if="reports.length" class="reports" :class="view">
        <ReportCard v-for="rep in reports" :key="rep.id" :report="rep" :view="view" :show-category="searching" />
      </section>

      <div v-else class="empty card">
        <AppIcon name="search" :size="28" />
        <template v-if="searching">
          <h3>{{ $tx('No reports found') }}</h3>
          <p>{{ $tx('Try a different search term or clear the filters.') }}</p>
          <button class="btn" @click="clearSearch">{{ $tx('Back to library') }}</button>
        </template>
        <template v-else>
          <h3>{{ $tx('No reports in {category} yet', { category: category?.label ? $tx(category.label) : $tx('this category') }) }}</h3>
          <p>{{ $tx('Create a custom report or seed this category on the backend.') }}</p>
          <RouterLink v-if="!session.hidden.includes('custom')" to="/custom/new" class="btn btn-primary">+ {{ $tx('New Custom Report') }}</RouterLink>
        </template>
      </div>
    </template>
  </div>
</template>

<style scoped>
.kpi-row {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 16px;
  margin-top: 24px;
}

.toolbar-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
  margin: 20px 0 6px;
}

.cat-desc {
  color: var(--muted);
  max-width: 60ch;
}

.filter-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
  margin: 18px 0 20px;
}

.muted-note {
  color: var(--muted);
}

.search-banner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 14px 18px;
  margin-top: 24px;
}

.sb-ic {
  color: var(--brand-600);
}

.reports.grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 18px;
}

.kpi-skel {
  height: 108px;
  border-radius: var(--radius-lg);
  background: linear-gradient(90deg, var(--border-soft), var(--brand-tint-shimmer), var(--border-soft));
  background-size: 200% 100%;
  animation: shimmer 1.3s linear infinite;
}

@keyframes shimmer {
  to {
    background-position: -200% 0;
  }
}

.kpi-note {
  grid-column: 1 / -1;
  color: var(--muted);
  font-size: 13px;
}

.reports.list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

@media (max-width: 1280px) {
  .reports.grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}

@media (max-width: 1100px) {
  .kpi-row {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .reports.grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 640px) {
  .kpi-row,
  .reports.grid {
    grid-template-columns: 1fr;
  }
}
.top-gap {
  margin-top: 24px;
}
</style>
