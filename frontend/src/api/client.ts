import type {
  AppList,
  AppTotal,
  BucketKey,
  DateRange,
  OngoingSession,
  PollerStatus,
  Tag,
  TagColor,
  TagGroup,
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

/* A request's JSON body, and the header that says so. */
function jsonBody(value: unknown): RequestInit {
  return { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(value) }
}

async function requestJson<T>(path: string, init: RequestInit = {}, query = ''): Promise<T> {
  const response = await fetch(`${API_URL}${path}${query}`, {
    ...init,
    headers: { Accept: 'application/json', ...init.headers },
  })

  if (!response.ok) {
    // FastAPI's HTTPException sends its message as `detail`: "Another tag has this name".
    // Other errors have no such text (a 422's detail is a list): the status says it.
    const body = await response.json().catch(() => undefined)
    const message = typeof body?.detail === 'string' ? body.detail : `${response.status} ${response.statusText} on ${path}`
    throw new ApiError(message, response.status)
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

/* Every tag group with its tags, each with the ids of its apps. */
export function fetchTagGroups(): Promise<TagGroup[]> {
  return getJson<TagGroup[]>('/tag-groups')
}

/* The name a person chose for an app. null, a blank name or the default one removes it. */
export function setAppDisplayName(
  appId: number,
  displayName: string | null,
): Promise<void> {
  return requestJson(`/apps/${appId}/display-name`, { method: 'PUT', ...jsonBody({ display_name: displayName }) })
}

/* In place of the app's tag in the same group, if it has one. */
export function addAppTag(appId: number, tagId: number): Promise<void> {
  return requestJson(`/apps/${appId}/tags/${tagId}`, { method: 'PUT' })
}

export function removeAppTag(appId: number, tagId: number): Promise<void> {
  return requestJson(`/apps/${appId}/tags/${tagId}`, { method: 'DELETE' })
}

/* A group with no tag. The name is trimmed; another group's name, case ignored, is refused. */
export function createTagGroup(name: string): Promise<void> {
  return requestJson('/tag-groups', { method: 'POST', ...jsonBody({ name }) })
}

export function renameTagGroup(tagGroupId: number, name: string): Promise<void> {
  return requestJson(`/tag-groups/${tagGroupId}/name`, { method: 'PUT', ...jsonBody({ name }) })
}

/* Deletes the group and its tags, and takes them off their apps. */
export function deleteTagGroup(tagGroupId: number): Promise<void> {
  return requestJson(`/tag-groups/${tagGroupId}`, { method: 'DELETE' })
}

/* A tag with no app, in a group. The name is trimmed; the name of another tag of the group, case ignored, is refused. */
export function createTag(tagGroupId: number, name: string): Promise<void> {
  return requestJson(`/tag-groups/${tagGroupId}/tags`, { method: 'POST', ...jsonBody({ name }) })
}

export function renameTag(tagId: number, name: string): Promise<void> {
  return requestJson(`/tags/${tagId}/name`, { method: 'PUT', ...jsonBody({ name }) })
}

/* null removes the colour. */
export function setTagColor(tagId: number, color: TagColor | null): Promise<void> {
  return requestJson(`/tags/${tagId}/color`, { method: 'PUT', ...jsonBody({ color }) })
}

/* Deletes the tag and takes it off its apps. */
export function deleteTag(tagId: number): Promise<void> {
  return requestJson(`/tags/${tagId}`, { method: 'DELETE' })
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
