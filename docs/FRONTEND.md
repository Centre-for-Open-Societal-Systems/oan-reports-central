# Frontend guide — Report Center SPA

## Stack

- Vue 3 + Vite 8  
- Vue Router  
- Chart.js / vue-chartjs  
- No sample KPI fixtures; all catalog/data from the BFF  

## Run

```bash
cd frontend
cp .env.example .env   # optional VITE_API_BASE_URL
npm install
npm run dev            # http://127.0.0.1:5173
```

Dev proxy (`vite.config.js`): `/api` → `http://127.0.0.1:8001` (adjust if API listens on 8000).

Production:

```bash
npm run build   # output: frontend/dist
```

## Routes

| Path | View |
|------|------|
| `/` | Report Library (default category grievance) |
| `/library/:category` | Library filtered by category |
| `/reports/:reportId` | Report detail + widgets |
| `/custom` | Custom & edited reports |
| `/custom/new` | Builder (`?id=` edit, `?base=` seed from library) |
| `/custom/map-zone`, `/custom/map-woreda` | Map settings |
| `/schedule` | Schedules |
| `/settings` | User/preferences, theme and language |
| `/signin` | Sign-in options (only when sign-in is on) |

## Key modules

| Path | Role |
|------|------|
| `src/api/client.js` | Fetch wrapper, `VITE_API_BASE_URL` |
| `src/api/reports.js` | Catalog, data, CRUD, settings, schedules |
| `src/api/mappers.js` | snake_case ↔ camelCase form payloads |
| `src/composables/useCatalog.js` | Reactive report list + previews |
| `src/composables/useStores.js` | save/remove/reset report, settings, schedules |
| `src/utils/dynamicData.js` | JSON parse, field discovery, client preview specs |
| `src/components/charts/SpecView.vue` | Renders chart/kpi/table/gauge/bignumber specs |
| `src/styles/tokens.css` | Every colour used by the SPA (brand, neutrals, status, charts, map ramps) |
| `src/utils/theme.js` | Reads colour tokens from JS (`cssVar`, `chartPalette`, `resolveColor`) |
| `src/composables/usePreferences.js` | Theme + language, sign-in session, sign-out |
| `src/i18n/` | `tx()` / `$tx()` translation and the `en.json` / `am.json` catalogues |

`App.vue` calls `loadCatalog()` and `loadSettings()` on mount.

## Colours

All colours are defined once, as CSS custom properties, in `src/styles/tokens.css`. Nothing else in `src/` may contain a colour literal:

- CSS: `color: var(--text)`, `border-color: var(--brand-600)`, `rgba(var(--brand-600-rgb), 0.16)` for a translucent shade.
- JS / Chart.js: `cssVar('--chart-1')`, `chartPalette()`, `withAlpha(color, 0.12)` from `src/utils/theme.js`.
- Chart specs from the API carry token references (`"color": "--series-1"`); `BaseChart` resolves them. Literal colours in a spec still work.

Themes are token sets selected by `data-theme` on `<html>`: `ati` (ATI (Default), also the `:root` values), `harvest-light` and `blue-nile`. To add a theme, add a `[data-theme='…']` block with every token to `tokens.css` and an entry to `THEMES` in `usePreferences.js`. A signed-in user's choice is saved with `PUT /api/me/preferences`; without sign-in it is kept in the browser.

`npm run build` runs `npm run check:colors` first and fails on any hex, `rgb()`/`hsl()` or named colour outside `tokens.css`. Add a token there instead of a literal. For a line that genuinely needs a literal, end it with a `colour-ok` comment.

## Language (English / Amharic)

Write UI text in English and wrap it: `{{ $tx('Save changes') }}` in templates, `tx('{n} reports', { n })` in scripts. Text from the API (report titles, labels) goes through `$tx` too. `tx` looks up the key `ui.` + snake_case of the English (`"Save changes"` → `ui.save_changes`, the rule used by the Report Center translation sheet) in the active language and falls back to the English.

`src/i18n/en.json` and `am.json` are generated from the translation sheet. `npm run check:i18n` lists texts that have no Amharic yet. Amharic text uses Noto Sans Ethiopic.

## Empty / error states

When upstreams are not configured, `/reports/{id}/data` returns widgets with empty/placeholder specs and `upstream.errors`. The UI must show that honestly — do not reinstate hard-coded sample numbers.

## Customising system reports

From Report Detail → **Customise** → builder with `?id=<reportId>` → Save → `PATCH /api/reports/{id}` → `is_customized=true`. Reset from Custom Reports list when available.

## Related

- [SPEC.md](./SPEC.md)  
- [SYSTEM_DESIGN.md](./SYSTEM_DESIGN.md)  
- [BACKEND.md](./BACKEND.md)  
