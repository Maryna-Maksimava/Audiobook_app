import { describe, expect, it } from 'vitest'
import type { Book } from './api'
import { bookLink, bookState, bookStatus, clock, fileSize, plural } from './format'

function book(p: Partial<Book> = {}, progress: Partial<Book['progress']> = {}): Book {
  return {
    id: 'b1', title: 'Т', file_type: 'epub', file_size: 1000, status: 'ready', language: 'ru',
    created_at: '2026-12-29T10:00:00Z', version: 1, voices: { narrator: 1, dialogue: null, emotions: true },
    position: null, failure: null,
    progress: { chapters: 3, chapters_annotated: 3, segments: 80, segments_ready: 0, segments_failed: 0, ...progress },
    ...p,
  }
}

describe('format', () => {
  it('Russian plurals', () => {
    expect([1, 2, 5, 11, 12, 21, 22, 25, 101, 111].map((n) => plural(n, ['глава', 'главы', 'глав'])))
      .toEqual(['глава', 'главы', 'глав', 'глав', 'глав', 'глава', 'главы', 'глав', 'глава', 'глав'])
  })

  it('clock and sizes', () => {
    expect(clock(492000)).toBe('08:12')
    expect(clock(3723000)).toBe('1:02:03')
    expect(clock(-5)).toBe('00:00')
    expect(fileSize(2516582)).toBe('2,4 МБ')
    expect(fileSize(300)).toBe('1 КБ')
  })

  it('book state follows the pipeline', () => {
    expect(bookState(book({ status: 'failed' }))).toBe('failed')
    expect(bookState(book({ status: 'extracting', language: null }))).toBe('reading')
    expect(bookState(book({ voices: null }))).toBe('choose')
    expect(bookState(book())).toBe('queued')
    expect(bookState(book({}, { segments_ready: 10 }))).toBe('voicing')
    expect(bookStatus(book({}, { segments_ready: 40 }))).toBe('Озвучено 50% · можно слушать')
    expect(bookState(book({}, { segments_ready: 77, segments_failed: 3 }))).toBe('ready')
    // all sentences so far voiced, but a chapter is still being annotated: not ready
    expect(bookState(book({}, { chapters_annotated: 2, segments_ready: 80 }))).toBe('voicing')
  })

  it('each state opens its screen', () => {
    expect(bookLink(book({ status: 'failed' }))).toBe('/books/b1/failed')
    expect(bookLink(book({ voices: null }))).toBe('/books/b1/setup')
    expect(bookLink(book())).toBe('/books/b1/progress')
    expect(bookLink(book({}, { segments_ready: 1 }))).toBe('/books/b1')
  })
})
