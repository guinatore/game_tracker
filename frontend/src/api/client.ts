import type {
  AppList,
  AppListItem,
  AppTotal,
  BucketKey,
  DateRange,
  OngoingSession,
  PollerStatus,
  Tag,
  TimelineDay,
  Timeseries,
} from './types'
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

async function requestJson<T>(path: string, init: RequestInit = {}, query = ''): Promise<T> {
  const response = await fetch(`${API_URL}${path}${query}`, {
    ...init,
    headers: { Accept: 'application/json', ...init.headers },
  })

  if (!response.ok) {
    throw new ApiError(`${response.status} ${response.statusText} on ${path}`, response.status)
  }

  // 204 No Content: nothing to read.
  if (response.status === 204) return undefined as T
  return (await response.json()) as T
}

function getJson<T>(path: string, params?: Record<string, string>): Promise<T> {
  const query = params && Object.keys(params).length ? `?${new URLSearchParams(params)}` : ''
  return requestJson<T>(path, { method: 'GET' }, query)
}

/* Server-sent events: `sessions-changed` when the poller sees a change (backend/events.py). */
export function openServerEvents(): EventSource {
  return new EventSource(`${API_URL}/events`)
}

/* Live sessions */
export function fetchOngoing(): Promise<OngoingSession[]> {
  return getJson<OngoingSession[]>('/ongoing')
}

/* Whether the poller tracks, is paused, or isn't running. */
export function fetchPollerStatus(): Promise<PollerStatus> {
  return getJson<PollerStatus>('/poller')
}

/* The Apps page: the recently opened apps, then every app. */
export function fetchApps(): Promise<AppList> {
  return getJson<AppList>('/apps')
}

/* Every tag with the ids of its apps. */
export function fetchTags(): Promise<Tag[]> {
  return getJson<Tag[]>('/tags')
}

/* The name a person chose for an app. null, a blank name or the default one removes it. */
export function setAppDisplayName(
  appId: number,
  displayName: string | null,
): Promise<Omit<AppListItem, 'last_seen_at' | 'is_open' | 'tag_ids'>> {
  return requestJson(`/apps/${appId}/display-name`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ display_name: displayName }),
  })
}

/* Set an app's tags to exactly these. */
export function setAppTags(appId: number, tagIds: number[]): Promise<void> {
  return requestJson(`/apps/${appId}/tags`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ tag_ids: tagIds }),
  })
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
runs past range.to (see get_app_totals in backend/api/totals.py).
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


/* One day as timeline lanes; `day` is "YYYY-MM-DD", local. */
export function fetchTimeline(day: string): Promise<TimelineDay> {
  return getJson<TimelineDay>('/timeline', { day })
}
