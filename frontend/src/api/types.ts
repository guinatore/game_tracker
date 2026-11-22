/*
Response shapes served by backend/api.py.

The backend stores naive *local* timestamps ("YYYY-MM-DD HH:MM:SS"), not UTC.
Anything we send back as a range must use the same convention - see
`toBackendTimestamp` in utils/datetime.ts.
*/

/*
The app a row belongs to, on every row of /ongoing and /summary and every
series of /timeseries. app_id identifies the app: two apps can share a name.
*/
export interface AppRef {
  app_id: number
  /** The name read from the exe, else one of the app's session names. */
  name: string
  /** SQLite boolean: 0 or 1. 1 when GET /api/apps/{app_id}/icon has a PNG. */
  has_icon: number
}

/* GET /api/ongoing - one row per live session. */
export interface OngoingSession extends AppRef {
  started_at: string
  last_updated_at: string
  activity_duration_seconds: number
  /** SQLite boolean: 0 or 1. */
  is_active_window: number // to check
  idle_duration_seconds: number
  /** SQLite boolean: 0 or 1. In the foreground with no input for 5 minutes. */
  is_idle: number
  open_since_seconds: number
}

/* GET /api/summary - foreground seconds grouped by app. */
export interface AppTotal extends AppRef {
  duration: number
  /** SQLite boolean: 0 or 1. */
  is_active_window: number // to check
  /** SQLite boolean: in the foreground with no input for 5 minutes. */
  is_idle: number
}

export type BucketKey = 'day' | 'week' | 'month'

/* One bucket's [start, end), clipped to the requested range. */
export interface TimeBucket {
  start: string
  end: string
}

/*
GET /api/timeseries - foreground seconds per app and per bucket.

`buckets` lists every bucket of the range, empty ones included, and each
series has one value per bucket in the same order.
*/
export interface Timeseries {
  bucket: BucketKey
  buckets: TimeBucket[]
  series: (AppRef & { durations: number[] })[]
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
