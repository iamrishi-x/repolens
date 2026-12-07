/** Page bounds for client-side paging; clamps out-of-range pages (e.g. after a filter shrinks the list). */
export function pageWindow(total: number, page: number, size: number) {
  const pages = Math.max(1, Math.ceil(total / size))
  const current = Math.min(Math.max(page, 0), pages - 1)
  return { pages, current, start: current * size, end: Math.min(total, (current + 1) * size) }
}

/** Numbers numerically, everything else as text; missing values sort first. */
export function compareValues(x: unknown, y: unknown): number {
  const a = x ?? '', b = y ?? ''
  return typeof a === 'number' && typeof b === 'number' ? a - b : String(a).localeCompare(String(b))
}
