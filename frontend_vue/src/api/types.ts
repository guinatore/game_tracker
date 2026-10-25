/*
Response shapes served by backend/api.py.

The backend stores naive *local* timestamps ("YYYY-MM-DD HH:MM:SS"), not UTC.
Anything we send back as a range must use the same convention - see
`toBackendTimestamp` in utils/datetime.ts.
*/

/* GET /api/ongoing - one row per live session. */
export interface OngoingSession {
  name: string
  started_at: string
  last_updated_at: string
  activity_duration_seconds: number
  /** SQLite boolean: 0 or 1. */
  is_active_window: number // to check
  idle_duration_seconds: number
  open_since_seconds: number
}

/* GET /api/summary (and legacy /api/today) - foreground seconds grouped by app. */
export interface AppTotal {
  name: string
  duration: number
  /** SQLite boolean: 0 or 1. */
  is_active_window: number // to check
}

/* Filter types. */

export type PeriodKey = 'today' | 'yesterday' | 'week' | 'month' | 'year'

export interface DateRange {
  /** Inclusive lower bound, local time. */
  from: Date
  /** Exclusive upper bound, local time: the midnight after the period's last day. */
  to: Date
  label: string
}
