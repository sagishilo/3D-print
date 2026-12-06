// Small display helpers (times in the browser's time zone). Dates and times follow the page's language (W2-D:
// Hebrew month and weekday names when <html lang="he">); numbers and money keep one format in both languages.

/** The locale for dates and times: Hebrew when the page is in Hebrew. */
export function uiLocale(): string {
  return typeof document !== 'undefined' && document.documentElement.lang === 'he' ? 'he-IL' : 'en-GB'
}

export function ago(fromMs: number, nowMs = Date.now()): string {
  if (!fromMs) return '—'
  const s = Math.max(0, (nowMs - fromMs) / 1000)
  if (s < 10) return `${s.toFixed(1)} s`
  if (s < 60) return `${Math.round(s)} s`
  if (s < 3600) return `${Math.round(s / 60)} min`
  if (s < 86400) return `${Math.round(s / 3600)} h`
  return `${Math.round(s / 86400)} d`
}

/** Hours, minutes and seconds in the page's language: "2 h 05 m" / "2 שע׳ 05 דק׳". */
export function units(): { h: string; m: string; s: string } {
  return uiLocale() === 'he-IL' ? { h: 'שע׳', m: 'דק׳', s: 'שנ׳' } : { h: 'h', m: 'm', s: 's' }
}

/** A length of time from minutes: "2 h 05 m", "50 m". */
export function hoursMinutes(total: number): string {
  const u = units()
  const h = Math.floor(total / 60)
  const m = total % 60
  return h ? `${h} ${u.h} ${String(m).padStart(2, '0')} ${u.m}` : `${m} ${u.m}`
}

export function duration(seconds: number | null | undefined): string {
  if (seconds == null || !Number.isFinite(seconds)) return '—'
  const s = Math.max(0, Math.round(seconds))
  if (s >= 60) return hoursMinutes(Math.floor(s / 60))
  return `${s} ${units().s}`
}

export function clock(iso: string | null | undefined): string {
  if (!iso) return '—'
  const d = new Date(iso)
  return Number.isNaN(d.getTime()) ? '—' : d.toLocaleTimeString(uiLocale(), { hour12: false })
}

export function dateTime(iso: string | null | undefined): string {
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return '—'
  return d.toLocaleString(uiLocale(), { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', hour12: false })
}

export function bytes(n: number | null | undefined): string {
  if (n == null) return '—'
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  let v = n
  let i = 0
  while (v >= 1024 && i < units.length - 1) {
    v /= 1024
    i += 1
  }
  return `${v >= 10 || i === 0 ? Math.round(v) : v.toFixed(1)} ${units[i]}`
}

export function count(n: number | null | undefined): string {
  return n == null ? '—' : n.toLocaleString('en-US')
}

export function temp(value: number | null | undefined): string {
  return value == null ? '—' : String(Math.round(value))
}

export function pct(progress: number | null | undefined): string {
  return progress == null ? '—' : `${Math.round(progress * 100)}%`
}

/** Agorot (integer) as shekels. */
export function shekels(agorot: number | null | undefined): string {
  if (agorot == null) return '—'
  return `₪${(agorot / 100).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
}

export function title(s: string): string {
  return s ? s[0].toUpperCase() + s.slice(1) : s
}
