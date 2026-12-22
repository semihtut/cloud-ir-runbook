# site

Astro static site. `python -m pipeline export-queries out/queries.json` first, then:

- `npm run build` (add `FIXTURES=1` to use `tests/fixtures/results`; `SITE_BASE=/sub` for a sub-path)
- `npm test` (vitest) · `npm run test:dist` (checks `dist/`) · `npm run check` (build + both)
- `npm run test:e2e`: browser click-through of `dist/`; needs playwright, so it is not in `check`.
  `PW_DIR=<folder whose node_modules has playwright-core> CHROME_PATH=<chromium binary> npm run test:e2e`.
  Without Playwright it prints "e2e skipped: ..." and exits 0.
