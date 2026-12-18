#!/usr/bin/env node
// Lists English texts in src/i18n/en.json that have no Amharic yet in src/i18n/am.json.
// Untranslated texts fall back to English at runtime, so this is a report, not a failure;
// pass --strict to exit non-zero when something is missing.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

const read = (f) => JSON.parse(readFileSync(fileURLToPath(new URL(`../src/i18n/${f}`, import.meta.url)), 'utf8'))
const en = read('en.json')
const am = read('am.json')

const missing = Object.keys(en).filter((k) => !am[k])
for (const k of missing) console.log(`${k}\t${en[k]}`)
console.log(`\n${Object.keys(en).length - missing.length} of ${Object.keys(en).length} texts have Amharic; ${missing.length} missing.`)
if (missing.length && process.argv.includes('--strict')) process.exit(1)
