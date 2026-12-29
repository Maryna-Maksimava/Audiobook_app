import { describe, expect, it } from 'vitest'
import type { Segment } from '../api'
import { DEFAULT_MS_PER_CHAR, durations, elapsed, locate, msPerChar, nextIndex, paragraphs, prevIndex, readyUntil, total } from './timeline'

let n = 0
function seg(text: string, audio: number | null, opts: Partial<Segment> = {}): Segment {
  const i = n++
  return {
    id: `s${i}`, position: i, paragraph: opts.paragraph ?? 0, text, is_dialogue: false, emotion: null,
    audio: audio === null ? null : { url: `/a/${i}`, duration_ms: audio }, failed: false, ...opts,
  }
}

describe('timeline', () => {
  it('estimates sentences without audio from their length', () => {
    const s = [seg('a'.repeat(10), 1000), seg('b'.repeat(20), null), seg('c'.repeat(5), null, { failed: true })]
    expect(msPerChar(s)).toBe(DEFAULT_MS_PER_CHAR) // too little audio to learn the pace
    expect(durations(s)).toEqual([1000, 20 * DEFAULT_MS_PER_CHAR, 0])
  })

  it('learns the pace from the audio it has', () => {
    const s = [seg('x'.repeat(300), 30000), seg('y'.repeat(100), null)]
    expect(msPerChar(s)).toBe(100)
    expect(durations(s)[1]).toBe(10000)
  })

  it('maps time to sentence and back', () => {
    const d = [1000, 2000, 500]
    expect(total(d)).toBe(3500)
    expect(elapsed(d, 1, 250)).toBe(1250)
    expect(locate(d, 1250)).toEqual({ index: 1, offset: 250 })
    expect(locate(d, 0)).toEqual({ index: 0, offset: 0 })
    expect(locate(d, 3000)).toEqual({ index: 2, offset: 0 })
    expect(locate(d, 99999)).toEqual({ index: 2, offset: 0 })
  })

  it('ready part ends at the first sentence still waiting; failed ones do not stop it', () => {
    const s = [seg('a', 1000), seg('b', null, { failed: true }), seg('c', 2000), seg('d', null), seg('e', 500)]
    expect(readyUntil(s, durations(s))).toBe(3000)
  })

  it('next and previous skip failed sentences', () => {
    const s = [seg('a', 1), seg('b', null, { failed: true }), seg('c', 1)]
    expect(nextIndex(s, 0)).toBe(2)
    expect(nextIndex(s, 2)).toBe(-1)
    expect(prevIndex(s, 2)).toBe(0)
    expect(prevIndex(s, 0)).toBe(-1)
  })

  it('groups sentences into paragraphs', () => {
    const s = [seg('a', 1, { paragraph: 0 }), seg('b', 1, { paragraph: 0 }), seg('c', 1, { paragraph: 1 })]
    expect(paragraphs(s).map((p) => p.segs.length)).toEqual([2, 1])
  })
})
