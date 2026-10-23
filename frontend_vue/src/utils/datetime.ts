/*
Date helpers. Everything here works in the browser's local timezone, because
that is what the backend stores. 
*/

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
  const pad = (n: number) => String(n).padStart(2, '0')
  return (
    `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}` +
    ` ${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`
  )
}
