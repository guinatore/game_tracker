/*
Response shapes served by backend/api/.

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
  /** The name a person chose, else the name read from the exe, else the exe file name. */
  name: string
}

/* GET /api/ongoing - one row per live session. */
export interface OngoingSession extends AppRef {
  started_at: string
  last_updated_at: string
  activity_duration_seconds: number
  /** In the foreground. */
  is_foreground_window: boolean
  idle_duration_seconds: number
  /** In the foreground with no input for 5 minutes. */
  is_idle: boolean
  open_since_seconds: number
}

/*
GET /api/poller. not_running: no poller writes to the server's data folder
(crashed, killed, not started).
*/
export interface PollerStatus {
  status: 'tracking' | 'paused' | 'not_running'
}

/* GET /api/summary - foreground seconds grouped by app. */
export interface AppTotal extends AppRef {
  duration: number
  /** Its open session is in the foreground. */
  is_foreground_window: boolean
  /** Its open session is in the foreground with no input for 5 minutes. */
  is_idle: boolean
}

/* GET /api/apps - the Apps page. `name` is `display_name`, else `default_name`. */
export interface AppListItem extends AppRef {
  /** The name from the app's store, else the exe's, else the exe file name. */
  default_name: string
  /** Where default_name comes from: the store, the exe's version resource, or the file name. */
  default_name_source: 'steam' | 'version_info' | 'stem'
  /** The name a person chose, null when they didn't. */
  display_name: string | null
  exe_path: string | null
  /** The ids of its tags: their names are in GET /api/tag-groups. */
  tag_ids: number[]
  /** The poller's last update of the app's sessions. null when it has none. */
  last_seen_at: string | null
  is_open: boolean
}

export interface AppList {
  /** In the foreground in the last 30 days, the most foreground time first. */
  recently_opened: AppListItem[]
  /** Every app by name, the recent ones included. */
  all: AppListItem[]
}

/* The colours a tag can have: the backend's TagColor. Each is drawn from tokens.css. */
export const TAG_COLORS = ['red', 'orange', 'yellow', 'green', 'teal', 'blue', 'violet', 'pink'] as const
export type TagColor = (typeof TAG_COLORS)[number]

/* A tag of a TagGroup, those with no app too (docs/tags.md). */
export interface Tag {
  tag_id: number
  name: string
  /** null: no colour, the neutral chip. */
  color: TagColor | null
  /** A tag the code ships (tag.default_key): it can't be deleted. */
  is_default: boolean
  app_ids: number[]
}

/* GET /api/tag-groups - every group, the default one first, each with its tags by name. */
export interface TagGroup {
  tag_group_id: number
  name: string
  /** The group of the default tags (tag_group.default_key): it can't be deleted. */
  is_default: boolean
  tags: Tag[]
}

/* hour counts when the activity happened; the others count sessions by start day. */
export type BucketKey = 'hour' | 'day' | 'week' | 'month'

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

/* GET /api/timeline - one day as lanes. Times are hours since its midnight (14.5 is 14:30), clipped to the day. */
export interface TimelineSpan {
  app_id: number
  start: number
  end: number
}

export interface TimelineDay {
  day: string
  /** Minutes per bucket. */
  bucket_minutes: number
  /** One lane each, the most active first. */
  apps: (AppRef & { duration: number })[]
  /** The sessions: from start to last update. */
  open: TimelineSpan[]
  /** The foreground, in buckets: each bucket goes to the app most in front during it. */
  foreground: (TimelineSpan & { is_idle: boolean })[]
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
