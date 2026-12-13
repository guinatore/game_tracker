import type { AppTotal, BucketKey, DateRange, OngoingSession, TimelineDay, Timeseries } from './types'
import { toBackendTimestamp } from '@/utils/datetime'

const API_URL = '/api'

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message)
    this.name = 'ApiError'
  }
}

async function getJson<T>(path: string, params?: Record<string, string>): Promise<T> {
  const query = params && Object.keys(params).length ? `?${new URLSearchParams(params)}` : ''

  const response = await fetch(`${API_URL}${path}${query}`, {
    method: 'GET',
    headers: { Accept: 'application/json' },
  })

  if (!response.ok) {
    throw new ApiError(`${response.status} ${response.statusText} on ${path}`, response.status)
  }

  return (await response.json()) as T
}

/* Server-sent events: `sessions-changed` when the poller sees a change (backend/events.py). */
export function openServerEvents(): EventSource {
  return new EventSource(`${API_URL}/events`)
}

/* Live sessions */
export function fetchOngoing(): Promise<OngoingSession[]> {
  return getJson<OngoingSession[]>('/ongoing')
}

/*
An app's icon, for an <img>. A 404 when the app has none.
*/
export function appIconUrl(appId: number): string {
  return `${API_URL}/apps/${appId}/icon`
}

/*
Foreground totals per app over a range.

A session counts entirely in the range containing its start, even when it
runs past range.to (see get_app_totals in backend/api.py).
*/
export function fetchAppTotals(range: DateRange): Promise<AppTotal[]> {
  return getJson<AppTotal[]>('/summary', {
    from: toBackendTimestamp(range.from),
    to: toBackendTimestamp(range.to),
  })
}

/*
Foreground seconds per app and per bucket over a range.

The backend computes the bucket boundaries and returns all of them, so the
response is the chart's x-axis as is: nothing to fill in or align here.
*/
export function fetchTimeseries(range: DateRange, bucket: BucketKey): Promise<Timeseries> {
  return getJson<Timeseries>('/timeseries', {
    from: toBackendTimestamp(range.from),
    to: toBackendTimestamp(range.to),
    bucket,
  })
}


/* Capability flags. */

export const APPS_ENDPOINT_AVAILABLE: boolean = false

/* One day as timeline lanes; `day` is "YYYY-MM-DD", local. */
export function fetchTimeline(day: string): Promise<TimelineDay> {
  return getJson<TimelineDay>('/timeline', { day })
}
