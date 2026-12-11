# frontend

Vue 3 + Vite + TypeScript frontend. Builds to static files (`dist/`), which
`backend/main.py` serves at `/`.

Installing, building and running it: see the [main README](../README.md).

## Tooling notes

- `npm run dev` serves on `:5173` and proxies `/api` to the dev backend on
  `:8000` (`vite.config.ts`), so the dev and built frontends talk to the same
  backend.
- `npm run typecheck` runs `vue-tsc`. It is deliberately not part of
  `npm run build`, so a type error never blocks you from seeing the app.
- `npm run inspect` clicks through the dev frontend in a headless Edge (or
  Chrome): the sidebar, the settings, the filters. It reports a click that lands
  on the wrong element, and the page's JS errors and Vue warnings, and exits
  with 1 on any of them. `npm run inspect -- http://localhost:8765/` for prod.
  Needs the backend running: it checks `/api/ongoing` first and stops with a
  message if it doesn't answer (`scripts/inspect.mjs`, its steps at the top).
  Takes about 14 s, measured 2026-12-11: 12.1 s are fixed waits for the page to
  settle (3 s after loading, 1.5 s after opening the dashboard or the
  experiments, 1 s after changing day, 0.6 s after the other clicks), the rest
  starts and closes the browser. Without a backend it stops in under 0.5 s.

## Where things live

| Path | Role |
|---|---|
| `src/api/` | Typed fetch wrappers + the response shapes from `backend/api.py` |
| `src/composables/` | Shared reactive state: filters, the 1 Hz clock, polling, server events, the palette and dark/light picked in Settings |
| `src/charts/` | Chart.js registration, the CSS-token → Chart.js colour bridge, and the chart palettes (`palettes.ts`) |
| `src/components/` | Presentational pieces, grouped by feature (`dashboard/`, `ongoing/`, `ui/`) |
| `src/views/` | The pages: Live, Dashboard, Settings. `App.vue` holds the sidebar that links them |
| `src/router/` | Hash-history routes, so FastAPI's static serving needs no catch-all |
| `src/utils/` | Date (local timezone) and duration formatting helpers |
| `src/styles/tokens.css` | **Every colour in the app**, but the apps' colours in the charts: those come from the palette picked in Settings (`src/charts/palettes.ts`). Dark by default, the `:root[data-theme="light"]` block for light mode (`useColorMode.ts` sets the attribute) |

## Live durations

Backend values are authoritative, fetched every 30s, and right away when the
backend sends a `sessions-changed` server-sent event (`useServerEvents`): the
poller reports focus and idle changes. Between fetches the UI
ticks locally: `displayed = value_from_backend + (now - reconciledAt)`, driven
by one shared `performance.now()` clock (`useLiveClock`). Monotonic, so a system
clock adjustment can't make a running chronometer jump backwards.

Both triggers live in `usePolling.ts`: components consume `data` /
`reconciledAt` either way.
