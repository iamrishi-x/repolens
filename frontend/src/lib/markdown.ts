/** "## " headings of a Markdown document, ignoring headings inside fenced code blocks. */
export function sectionHeadings(md: string): string[] {
  const out: string[] = []
  let fenced = false
  for (const line of md.split('\n')) {
    if (/^\s*```/.test(line)) fenced = !fenced
    else if (!fenced && /^## /.test(line)) out.push(line.slice(3).trim())
  }
  return out
}

/** [start, end) line range of the "## heading" section, or null. */
function sectionRange(lines: string[], heading: string): [number, number] | null {
  let fenced = false, start = -1
  for (let i = 0; i < lines.length; i++) {
    if (/^\s*```/.test(lines[i])) fenced = !fenced
    else if (!fenced && /^## /.test(lines[i])) {
      if (start >= 0) return [start, i]
      if (lines[i].slice(3).trim() === heading) start = i
    }
  }
  return start >= 0 ? [start, lines.length] : null
}

/** Replace one "## " section of `doc` with the same-named section from `fresh`. Returns null if either lacks it. */
export function replaceSection(doc: string, fresh: string, heading: string): string | null {
  const a = doc.split('\n'), b = fresh.split('\n')
  const ra = sectionRange(a, heading), rb = sectionRange(b, heading)
  if (!ra || !rb) return null
  const body = b.slice(rb[0], rb[1])
  if (ra[1] < a.length && body.length && body[body.length - 1].trim() !== '') body.push('')
  return [...a.slice(0, ra[0]), ...body, ...a.slice(ra[1])].join('\n')
}
