# frontend_vue

Vue 3 + Vite + TypeScript frontend. Builds to static files; FastAPI serves them.

## First run

Node 20+ is required (`winget install OpenJS.NodeJS.LTS`).

```
cd frontend_vue
npm install
npm run build      # emits dist/, which backend/main.py picks up automatically
```

Then `fastapi dev` from the repo root and visit `localhost:8000`.

## Developing

```
fastapi dev              # terminal 1, repo root - serves the API on :8000
cd frontend_vue && npm run dev   # terminal 2 - HMR on :5173
```

Visit `localhost:5173`. Vite proxies `/api` through to FastAPI, so both
frontends talk to the same backend.

`npm run typecheck` runs `vue-tsc` — it is deliberately not part of `npm run
build`, so a type error never blocks you from seeing the app.

## Where things live

| Path | Role |
|---|---|
| `src/api/` | Typed fetch wrappers + the response shapes from `backend/api.py` |
| `src/composables/` | Shared reactive state: filters, the 1 Hz clock, polling |
| `src/charts/` | Chart.js registration and the CSS-token → Chart.js colour bridge |
| `src/components/` | Presentational pieces, grouped by feature |
| `src/views/` | The two pages |
| `src/styles/tokens.css` | **Every colour in the app.** Dark by default |

## Live durations

Backend values are authoritative, fetched every 30s. Between fetches the UI
ticks locally: `displayed = value_from_backend + (now - reconciledAt)`, driven
by one shared `performance.now()` clock (`useLiveClock`). Monotonic, so a system
clock adjustment can't make a running chronometer jump backwards.

Swapping polling for SSE later means rewriting `usePolling.ts` only —
components consume `data` / `reconciledAt` either way.

