#!/usr/bin/env node
/**
 * Fails when a colour literal appears in frontend/src outside src/styles/tokens.css.
 * Use a token instead: var(--brand-600), rgba(var(--brand-600-rgb), 0.2), or
 * cssVar('--chart-1') from src/utils/theme.js.
 * A line that really needs a literal can end with the comment `colour-ok`.
 */
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join, relative, sep } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = fileURLToPath(new URL('../src', import.meta.url))
const ALLOWED = new Set(['styles/tokens.css'])
const EXT = /\.(vue|css|js|ts|mjs)$/
const RULES = [
  { name: 'hex colour', re: /#[0-9a-fA-F]{3,8}\b/ },
  { name: 'rgb()/hsl() with literal numbers', re: /\b(rgba?|hsla?)\(\s*\d/ },
  { name: 'named colour', re: /(?:^|[\s:,(])(white|black)\s*[;,)!]/ },
]

function* walk(dir) {
  for (const name of readdirSync(dir)) {
    const p = join(dir, name)
    if (statSync(p).isDirectory()) yield* walk(p)
    else if (EXT.test(name)) yield p
  }
}

const problems = []
for (const file of walk(root)) {
  const rel = relative(root, file).split(sep).join('/')
  if (ALLOWED.has(rel)) continue
  readFileSync(file, 'utf8')
    .split('\n')
    .forEach((line, i) => {
      if (line.includes('colour-ok')) return
      for (const { name, re } of RULES) {
        const m = line.match(re)
        if (m) problems.push(`src/${rel}:${i + 1}  ${name} "${m[0].trim()}"  ->  use a token from src/styles/tokens.css`)
      }
    })
}

if (problems.length) {
  console.error(`Colour literals found outside src/styles/tokens.css (${problems.length}):\n` + problems.join('\n'))
  process.exit(1)
}
console.log('check:colors OK: every colour comes from src/styles/tokens.css')
