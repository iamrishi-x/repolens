import { describe, expect, it } from 'vitest'
import { compareValues, pageWindow } from './table'

describe('pageWindow', () => {
  it('splits into pages and clamps out-of-range pages', () => {
    expect(pageWindow(198, 0, 50)).toEqual({ pages: 4, current: 0, start: 0, end: 50 })
    expect(pageWindow(198, 3, 50)).toEqual({ pages: 4, current: 3, start: 150, end: 198 })
    expect(pageWindow(198, 9, 50).current).toBe(3)  // list shrank after filtering
    expect(pageWindow(0, 2, 50)).toEqual({ pages: 1, current: 0, start: 0, end: 0 })
  })
})

describe('compareValues', () => {
  it('sorts numbers numerically and text alphabetically', () => {
    expect([10, 9, 100].sort(compareValues)).toEqual([9, 10, 100])
    expect(['POST', 'GET', 'DELETE'].sort(compareValues)).toEqual(['DELETE', 'GET', 'POST'])
    expect([null, 'b', 'a'].sort(compareValues)).toEqual([null, 'a', 'b'])  // (Array.sort always puts undefined last itself)
  })
})
