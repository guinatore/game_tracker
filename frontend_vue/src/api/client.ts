import type {  AppTotal, DateRange, OngoingSession } from './types'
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

/* Live sessions */
export function fetchOngoing(): Promise<OngoingSession[]> {
  return getJson<OngoingSession[]>('/ongoing')
}

/*
Foreground totals per app over a range.

A session counts entirely in the range containing its start, even when it
runs past range.to (see get_app_totals in backend/api.py).
*/
export function fetchAppTotals(range: DateRange): Promise<AppTotal[]> {
  if (!SUMMARY_ENDPOINT_AVAILABLE) {
    return getJson<AppTotal[]>('/today')
  }

  return getJson<AppTotal[]>('/summary', {
    from: toBackendTimestamp(range.from),
    to: toBackendTimestamp(range.to),
  })
}


/* Capability flags. */

export const SUMMARY_ENDPOINT_AVAILABLE: boolean = true
export const TIMESERIES_ENDPOINT_AVAILABLE: boolean = false
export const APPS_ENDPOINT_AVAILABLE: boolean = false
