import { describe, expect, it } from 'vitest'
import { replaceSection, sectionHeadings } from './markdown'

const doc = '# T\n\n## One\nold one\n\n```md\n## not a heading\n```\n\n## Two\nold two\n'
const fresh = '# T\n\n## One\nnew one\n\n## Two\nnew two\nmore\n'

describe('markdown sections', () => {
  it('lists headings outside code fences', () => {
    expect(sectionHeadings(doc)).toEqual(['One', 'Two'])
  })
  it('replaces only the chosen section', () => {
    expect(replaceSection(doc, fresh, 'Two')).toBe('# T\n\n## One\nold one\n\n```md\n## not a heading\n```\n\n## Two\nnew two\nmore\n')
    const one = replaceSection(doc, fresh, 'One')!
    // the fenced block belongs to section One, so it is replaced along with it; section Two is untouched
    expect(one).toBe('# T\n\n## One\nnew one\n\n## Two\nold two\n')
  })
  it('returns null when a section is missing', () => {
    expect(replaceSection(doc, fresh, 'Three')).toBeNull()
  })
})
