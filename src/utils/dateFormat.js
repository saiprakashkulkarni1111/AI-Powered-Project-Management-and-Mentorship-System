/**
 * Shared UTC-to-Local Timestamp Formatting Helpers for AETHERIS.
 *
 * Ensures ISO timestamps stored in UTC (with or without a trailing 'Z')
 * are parsed accurately as UTC and displayed in the user's local timezone.
 */

export function parseUtcDate(value) {
  if (!value) return null;
  if (value instanceof Date) {
    return Number.isNaN(value.getTime()) ? null : value;
  }
  const raw = String(value).trim();
  if (!raw) return null;
  // Pure YYYY-MM-DD date string — avoid timezone rollover
  if (/^\d{4}-\d{2}-\d{2}$/.test(raw)) {
    const [y, m, d] = raw.split('-').map(Number);
    const localDate = new Date(y, m - 1, d);
    return Number.isNaN(localDate.getTime()) ? null : localDate;
  }
  // ISO timestamp missing explicit timezone offset/Z -> treat as UTC
  const hasTz = /(?:Z|[+-]\d{2}:?\d{2})$/i.test(raw);
  const normalized = !hasTz && /^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}/.test(raw)
    ? `${raw.replace(' ', 'T')}Z`
    : raw;
  const parsed = new Date(normalized);
  return Number.isNaN(parsed.getTime()) ? null : parsed;
}

export function formatLocalDateTime(value, fallback = '—') {
  const dt = parseUtcDate(value);
  if (!dt) return fallback;
  return dt.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function formatLocalShortDate(value, fallback = '—') {
  const dt = parseUtcDate(value);
  if (!dt) return fallback;
  return dt.toLocaleDateString(undefined, {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  });
}

export function formatLocalTime(value, fallback = '') {
  const dt = parseUtcDate(value);
  if (!dt) return fallback;
  return dt.toLocaleTimeString(undefined, {
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function formatLocalCompactDateTime(value, fallback = '') {
  const dt = parseUtcDate(value);
  if (!dt) return fallback;
  return dt.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}
