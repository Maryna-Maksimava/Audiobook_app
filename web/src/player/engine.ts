// The player: plays a book sentence by sentence (one audio file per sentence, as-built §13).
//
// - The audio is fetched with fetch() and played from a blob URL: an <audio> element cannot send the
//   X-User-Id header (after S5: the token), and fetching ahead removes the gap between sentences.
// - A sentence without audio yet: the player waits ("готовится"), asks the server to voice it first
//   (POST /priority) and polls the chapter every 3 s until the audio is there.
// - A failed sentence is skipped. At the end of a chapter the next one is loaded.
// - The position is saved on pause, every 10 s while playing and when the page is hidden.
import { reactive, toRaw } from 'vue'
import { api, type BookDetail, type Chapter, type Segment } from '../api'
import { userId } from '../user'
import { durations, elapsed, locate, nextIndex, prevIndex, readyUntil, total } from './timeline'

export const SPEEDS = [1, 1.25, 1.5, 1.75, 2, 0.75]
const AHEAD = 3 // sentences fetched in advance
const POLL_MS = 3000
const SAVE_MS = 10000

export type Sleep = { kind: 'off' } | { kind: 'time'; endsAt: number; fade: boolean } | { kind: 'chapter'; fade: boolean }

export interface PlayerState {
  book: BookDetail | null
  chapter: Chapter | null
  index: number          // current sentence in `chapter.segments`
  offset: number         // ms inside it
  playing: boolean       // the user wants it to play
  waiting: boolean       // playing, but the current sentence has no audio yet
  error: string | null
  rate: number
  sleep: Sleep
  now: number            // for the sleep countdown
}

export class Player {
  state: PlayerState = reactive({
    book: null, chapter: null, index: 0, offset: 0, playing: false, waiting: false, error: null,
    rate: Number(localStorage.getItem('ab.rate')) || 1, sleep: { kind: 'off' }, now: Date.now(),
  })

  private el = new Audio()
  private blobs = new Map<string, Promise<string>>() // audio url -> blob url
  private loadedUrl: string | null = null
  private wanted = new Set<string>()
  private pollTimer = 0
  private saveTimer = 0
  private tickTimer = 0
  private raf = 0
  private bookId: string
  private disposed = false

  constructor(bookId: string) {
    this.bookId = bookId
    this.el.preload = 'auto'
    this.el.addEventListener('ended', () => this.onEnded())
    this.el.addEventListener('error', () => {
      if (this.el.src) this.fail('не удалось воспроизвести звук')
    })
    document.addEventListener('visibilitychange', this.onHidden)
    window.addEventListener('pagehide', this.onHidden)
    this.mediaSession()
  }

  // ---- reading the state -------------------------------------------------------------------------------

  get segments(): Segment[] {
    return this.state.chapter?.segments ?? []
  }

  get current(): Segment | null {
    return this.segments[this.state.index] ?? null
  }

  /** Timeline of the open chapter, for the bar. */
  timeline() {
    const d = durations(this.segments)
    return {
      elapsed: elapsed(d, this.state.index, this.state.offset),
      total: total(d),
      ready: readyUntil(this.segments, d),
    }
  }

  // ---- loading -------------------------------------------------------------------------------------------

  /** Load the book at the saved position, or at chapter `chapter` when the user picked one. */
  async open(chapter?: number): Promise<void> {
    const book = await api.book(this.bookId)
    this.state.book = book
    const pos = book.position
    const picked = chapter !== undefined && chapter >= 0 && chapter < book.chapters.length
    const n = picked ? chapter : pos ? pos.chapter : Math.max(0, book.chapters.findIndex((c) => c.segments_ready > 0))
    await this.loadChapter(n)
    if (pos && pos.chapter === n) {
      const i = this.segments.findIndex((s) => s.id === pos.segment_id)
      if (i >= 0) {
        this.state.index = i
        this.state.offset = pos.offset_ms
      }
    }
    this.pollLoop()
  }

  private async loadChapter(n: number): Promise<void> {
    this.state.chapter = await api.chapter(this.bookId, n)
    this.state.index = 0
    this.state.offset = 0
  }

  /** Refresh the open chapter and the book (new audio, progress of the other chapters). */
  private async refresh(): Promise<void> {
    if (!this.state.chapter) return
    const [book, ch] = await Promise.all([api.book(this.bookId), api.chapter(this.bookId, this.state.chapter.position)])
    if (this.disposed) return
    this.state.book = book
    if (ch !== toRaw(this.state.chapter) && ch.position === this.state.chapter.position) {
      this.state.chapter = ch
      if (this.state.waiting && this.current?.audio) this.start()
      else if (this.state.waiting && this.current?.failed) this.onEnded()
      else if (this.state.playing) this.prefetch()
    }
  }

  private pollLoop = async (): Promise<void> => {
    if (this.disposed) return
    const missing = this.segments.some((s) => !s.audio && !s.failed)
    const bookBusy = this.state.book?.chapters.some((c) => !c.text_ready || c.segments_ready + c.segments_failed < c.segments)
    if ((missing || bookBusy) && document.visibilityState === 'visible') {
      try { await this.refresh() } catch { /* next round */ }
    }
    this.pollTimer = window.setTimeout(this.pollLoop, POLL_MS)
  }

  // ---- audio ---------------------------------------------------------------------------------------------

  private blob(url: string): Promise<string> {
    let p = this.blobs.get(url)
    if (!p) {
      p = fetch(url, { headers: { 'X-User-Id': userId() } })
        .then((r) => {
          if (!r.ok) throw new Error(`audio ${r.status}`)
          return r.blob()
        })
        .then((b) => URL.createObjectURL(b))
      p.catch(() => this.blobs.delete(url))
      this.blobs.set(url, p)
    }
    return p
  }

  /** Fetch the next sentences; forget blobs far behind. */
  private prefetch(): void {
    const keep = new Set<string>()
    let i = this.state.index
    for (let k = 0; k <= AHEAD && i >= 0; k++) {
      const s = this.segments[i]
      if (s?.audio) {
        keep.add(s.audio.url)
        void this.blob(s.audio.url).catch(() => undefined)
      }
      i = nextIndex(this.segments, i)
    }
    if (this.loadedUrl) keep.add(this.loadedUrl)
    for (const [url, p] of this.blobs) {
      if (!keep.has(url) && this.blobs.size > AHEAD * 3) {
        this.blobs.delete(url)
        void p.then((b) => URL.revokeObjectURL(b), () => undefined)
      }
    }
  }

  /** Play the current sentence from `state.offset`. */
  private async start(): Promise<void> {
    const seg = this.current
    if (!seg) return
    this.state.error = null
    if (seg.failed) return this.onEnded()
    if (!seg.audio) {
      this.state.waiting = true
      this.el.pause()
      this.want(seg)
      return
    }
    this.state.waiting = false
    const url = seg.audio.url
    try {
      if (this.loadedUrl !== url) {
        const src = await this.blob(url)
        if (this.current?.audio?.url !== url || !this.state.playing) return // moved on meanwhile
        this.el.src = src
        this.loadedUrl = url
      }
      this.el.playbackRate = this.state.rate
      this.el.defaultPlaybackRate = this.state.rate
      this.el.currentTime = this.state.offset / 1000
      await this.el.play()
      this.tick()
      this.prefetch()
    } catch (e) {
      if ((e as Error).name === 'AbortError') return // a newer start() interrupted this one
      this.fail(e instanceof Error && e.name === 'NotAllowedError' ? 'нажмите «Слушать», чтобы начать' : 'не удалось загрузить звук')
    }
  }

  private fail(msg: string): void {
    this.state.error = msg
    this.state.playing = false
    this.state.waiting = false
    this.el.pause()
  }

  private want(seg: Segment): void {
    if (this.wanted.has(seg.id)) return
    this.wanted.add(seg.id)
    void api.want(this.bookId, seg.id).catch(() => this.wanted.delete(seg.id))
  }

  private tick = (): void => {
    cancelAnimationFrame(this.raf)
    if (!this.state.playing) return
    // about 8 updates a second are enough for the bar and the clock
    const ms = this.el.currentTime * 1000
    if (!this.state.waiting && !this.el.paused && Math.abs(ms - this.state.offset) > 120) this.state.offset = ms
    this.sleepTick()
    this.raf = requestAnimationFrame(this.tick)
  }

  private async onEnded(): Promise<void> {
    const sleep = this.state.sleep
    const i = nextIndex(this.segments, this.state.index)
    if (i >= 0) {
      this.state.index = i
      this.state.offset = 0
      if (this.state.playing) await this.start()
      return
    }
    // end of the chapter
    if (sleep.kind === 'chapter') {
      this.state.sleep = { kind: 'off' }
      this.pause()
      return
    }
    const n = (this.state.chapter?.position ?? 0) + 1
    if (!this.state.book || n >= this.state.book.chapters.length) {
      this.pause()
      this.state.offset = this.current?.audio?.duration_ms ?? 0
      return
    }
    await this.loadChapter(n)
    if (this.state.playing) await this.start()
  }

  // ---- controls ------------------------------------------------------------------------------------------

  play(): void {
    this.state.playing = true
    void this.start()
    this.saveLoop()
  }

  pause(): void {
    if (!this.state.waiting && this.loadedUrl === this.current?.audio?.url) this.state.offset = this.el.currentTime * 1000
    this.state.playing = false
    this.state.waiting = false
    this.el.pause()
    this.el.volume = 1
    this.save()
  }

  toggle(): void {
    if (this.state.playing) this.pause()
    else this.play()
  }

  /** Go to a sentence of the open chapter (click on the text). */
  jump(index: number, offset = 0): void {
    if (index < 0 || index >= this.segments.length) return
    this.state.index = index
    this.state.offset = offset
    this.el.pause()
    const seg = this.current
    if (seg && !seg.audio && !seg.failed) this.want(seg)
    if (this.state.playing) void this.start()
    else this.save()
  }

  async next(): Promise<void> {
    const i = nextIndex(this.segments, this.state.index)
    if (i >= 0) return this.jump(i)
    const n = (this.state.chapter?.position ?? 0) + 1
    if (this.state.book && n < this.state.book.chapters.length) await this.openChapter(n)
  }

  async prev(): Promise<void> {
    if (this.state.offset > 2000) return this.jump(this.state.index)  // restart the sentence first
    const i = prevIndex(this.segments, this.state.index)
    if (i >= 0) return this.jump(i)
    const n = (this.state.chapter?.position ?? 0) - 1
    if (n >= 0) {
      await this.openChapter(n)
      this.jump(Math.max(0, this.segments.length - 1))
    }
  }

  /** Open a chapter from the chapter list. */
  async openChapter(n: number): Promise<void> {
    this.el.pause()
    this.loadedUrl = null
    await this.loadChapter(n)
    const seg = this.current
    if (seg && !seg.audio && !seg.failed) this.want(seg)
    if (this.state.playing) await this.start()
    else this.save()
  }

  /** Click on the bar: only inside the part that has audio. */
  seek(ms: number): void {
    const d = durations(this.segments)
    const { index, offset } = locate(d, Math.min(ms, readyUntil(this.segments, d)))
    this.jump(index, offset)
  }

  cycleRate(): void {
    const i = SPEEDS.indexOf(this.state.rate)
    this.state.rate = SPEEDS[(i + 1) % SPEEDS.length]
    this.el.playbackRate = this.state.rate
    localStorage.setItem('ab.rate', String(this.state.rate))
  }

  /** Voices changed (voice switch): the book answer has the new profile; refresh what is shown. */
  async reload(): Promise<void> {
    await this.refresh()
  }

  // ---- sleep timer ---------------------------------------------------------------------------------------

  setSleep(s: Sleep): void {
    this.state.sleep = s
    this.el.volume = 1
    clearInterval(this.tickTimer)
    if (s.kind === 'time') this.tickTimer = window.setInterval(() => this.sleepTick(), 1000)
  }

  private sleepTick(): void {
    const s = this.state.sleep
    this.state.now = Date.now()
    if (s.kind !== 'time') return
    const left = s.endsAt - this.state.now
    if (left <= 0) {
      this.setSleep({ kind: 'off' })
      this.pause()
    } else if (s.fade && left < 60000) {
      this.el.volume = Math.max(0.05, left / 60000)
    }
  }

  // ---- saving the position -------------------------------------------------------------------------------

  private save(keepalive = false): void {
    const seg = this.current
    if (!seg) return
    void api.savePosition(this.bookId, seg.id, this.state.offset, keepalive).catch(() => undefined)
  }

  private saveLoop(): void {
    clearInterval(this.saveTimer)
    this.saveTimer = window.setInterval(() => {
      if (this.state.playing) this.save()
    }, SAVE_MS)
  }

  private onHidden = (): void => {
    if (document.visibilityState === 'hidden') this.save(true)
  }

  // ---- lock screen and headset buttons -------------------------------------------------------------------

  private mediaSession(): void {
    if (!('mediaSession' in navigator)) return
    const ms = navigator.mediaSession
    ms.setActionHandler('play', () => this.play())
    ms.setActionHandler('pause', () => this.pause())
    ms.setActionHandler('previoustrack', () => void this.prev())
    ms.setActionHandler('nexttrack', () => void this.next())
  }

  setMetadata(title: string, chapter: string): void {
    if ('mediaSession' in navigator) navigator.mediaSession.metadata = new MediaMetadata({ title: chapter, album: title })
  }

  dispose(): void {
    this.disposed = true
    this.save(true)
    this.el.pause()
    this.el.removeAttribute('src')
    clearTimeout(this.pollTimer)
    clearInterval(this.saveTimer)
    clearInterval(this.tickTimer)
    cancelAnimationFrame(this.raf)
    document.removeEventListener('visibilitychange', this.onHidden)
    window.removeEventListener('pagehide', this.onHidden)
    for (const p of this.blobs.values()) void p.then((b) => URL.revokeObjectURL(b), () => undefined)
    if ('mediaSession' in navigator) {
      for (const a of ['play', 'pause', 'previoustrack', 'nexttrack'] as const) navigator.mediaSession.setActionHandler(a, null)
    }
  }
}
