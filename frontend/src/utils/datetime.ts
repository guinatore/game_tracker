/*
Date helpers. Everything here works in the browser's local timezone, because
that is what the backend stores.
*/
import { pad2 } from '@/utils/format'

/* The app's day and time, for toLocaleString() and its siblings: "14 Dec 2026", "02:54". */
export const DAY_FORMAT: Intl.DateTimeFormatOptions = { day: 'numeric', month: 'short', year: 'numeric' }
export const TIME_FORMAT: Intl.DateTimeFormatOptions = { hour: '2-digit', minute: '2-digit' }

export function startOfDay(date: Date): Date {
  const d = new Date(date)
  d.setHours(0, 0, 0, 0)
  return d
}

export function addDays(date: Date, days: number): Date {
  const d = new Date(date)
  d.setDate(d.getDate() + days)
  return d
}

/*
Format as the naive local string the backend's SQL compares against
("YYYY-MM-DD HH:MM:SS"). Deliberately NOT toISOString(), which would convert
to UTC and silently shift every range by the timezone offset.
*/
export function toBackendTimestamp(date: Date): string {
  return `${toDayString(date)} ${pad2(date.getHours())}:${pad2(date.getMinutes())}:${pad2(date.getSeconds())}`
}

/*
Inverse of toBackendTimestamp: read a naive backend string as local time.
Parsed by hand because `new Date("YYYY-MM-DD HH:MM:SS")` is not a format
the standard requires engines to accept. Milliseconds (".099") are dropped.
*/
export function fromBackendTimestamp(value: string): Date {
  const [year, month, day, hours, minutes, seconds] = value.split(/[- :]/).map(Number)
  return new Date(year, month - 1, day, hours, minutes, seconds)
}

/* The local day of `date` as "YYYY-MM-DD", the date input's and /timeline's format. */
export function toDayString(date: Date): string {
  return `${date.getFullYear()}-${pad2(date.getMonth() + 1)}-${pad2(date.getDate())}`
}

/* Inverse of toDayString: that day's local midnight. */
export function fromDayString(value: string): Date {
  const [year, month, day] = value.split('-').map(Number)
  return new Date(year, month - 1, day)
}
