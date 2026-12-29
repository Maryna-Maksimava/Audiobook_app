// Time inside one chapter. Every sentence is its own audio file (as-built §13), so the chapter's timeline is
// the sentences' durations one after the other. A sentence without audio yet gets an estimate from its
// length, so the bar and the total time do not jump much when the audio arrives.
import type { Segment } from '../api'

export const DEFAULT_MS_PER_CHAR = 70 // about 14 characters a second, a calm reading pace

/** Average milliseconds per character over the sentences that have audio. */
export function msPerChar(segs: Segment[]): number {
  let ms = 0
  let chars = 0
  for (const s of segs) {
    if (s.audio) {
      ms += s.audio.duration_ms
      chars += s.text.length
    }
  }
  return chars > 200 ? ms / chars : DEFAULT_MS_PER_CHAR
}

/** Length of each sentence on the timeline: its audio, an estimate, or 0 for a sentence that failed. */
export function durations(segs: Segment[], perChar = msPerChar(segs)): number[] {
  return segs.map((s) => (s.audio ? s.audio.duration_ms : s.failed ? 0 : Math.round(s.text.length * perChar)))
}

export function total(d: number[]): number {
  return d.reduce((a, b) => a + b, 0)
}

/** Time from the start of the chapter to `offset` ms into sentence `index`. */
export function elapsed(d: number[], index: number, offset: number): number {
  let t = 0
  for (let i = 0; i < index && i < d.length; i++) t += d[i]
  return t + Math.max(0, offset)
}

/** The sentence and the offset inside it at time `ms` of the chapter. */
export function locate(d: number[], ms: number): { index: number; offset: number } {
  let t = 0
  for (let i = 0; i < d.length; i++) {
    if (ms < t + d[i]) return { index: i, offset: ms - t }
    t += d[i]
  }
  return { index: Math.max(0, d.length - 1), offset: 0 }
}

/** End of the audio that can be played without a gap from the chapter start. Failed sentences are
 *  skipped by the player, so they do not stop the ready part. */
export function readyUntil(segs: Segment[], d: number[]): number {
  let t = 0
  for (let i = 0; i < segs.length; i++) {
    if (!segs[i].audio && !segs[i].failed) return t
    t += d[i]
  }
  return t
}

/** Index of the next sentence the player should go to after `index` (failed ones are skipped);
 *  -1 at the end of the chapter. */
export function nextIndex(segs: Segment[], index: number): number {
  for (let i = index + 1; i < segs.length; i++) if (!segs[i].failed) return i
  return -1
}

export function prevIndex(segs: Segment[], index: number): number {
  for (let i = index - 1; i >= 0; i--) if (!segs[i].failed) return i
  return -1
}

/** Sentences grouped into paragraphs, for the text view. */
export function paragraphs(segs: Segment[]): { n: number; segs: Segment[] }[] {
  const out: { n: number; segs: Segment[] }[] = []
  for (const s of segs) {
    const last = out[out.length - 1]
    if (last && last.n === s.paragraph) last.segs.push(s)
    else out.push({ n: s.paragraph, segs: [s] })
  }
  return out
}
