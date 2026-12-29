// Calls to the backend through the gateway (docs/web-api.md). Only `auth` and `library` are called.
import { authHeaders, refresh } from './auth'

export type Emotion = 'neutral' | 'joy' | 'sadness' | 'surprise' | 'fear' | 'anger'

export interface Progress {
  chapters: number
  chapters_annotated: number
  segments: number
  segments_ready: number
  segments_failed: number
}

export interface Book {
  id: string
  title: string
  file_type: 'pdf' | 'epub' | 'docx'
  file_size: number
  status: 'uploaded' | 'extracting' | 'ready' | 'failed'
  language: 'ru' | 'en' | null
  created_at: string
  version: number
  progress: Progress
  voices: { narrator: number; dialogue: number | null; emotions: boolean } | null
  position: { chapter: number; segment_id: string; offset_ms: number; updated_at: string } | null
  failure: { stage: string; code: string | null; attempts: number } | null
}

export interface ChapterSummary {
  position: number
  title: string
  first_line: string | null
  text_ready: boolean
  segments: number
  segments_ready: number
  segments_failed: number
  duration_ms: number | null
}

export interface BookDetail extends Book {
  chapters: ChapterSummary[]
}

export interface Segment {
  id: string
  position: number
  paragraph: number
  text: string
  is_dialogue: boolean
  emotion: Emotion | null
  audio: { url: string; duration_ms: number } | null
  failed: boolean
}

export interface Chapter {
  position: number
  title: string
  text_ready: boolean
  segments: Segment[]
}

export interface Voice {
  id: number
  code: string
  name: string
  model: string
  class: 'standard' | 'expressive'
  languages: string[]
  emotions: boolean
  sample_url: string | null
}

export interface Credit {
  name: string
  role: string
  licence: string
  attribution: string
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message)
  }
}

const BASE = '/api/library'

// Called when the server no longer accepts the session (main.ts sends the user to the sign-in screen).
let signedOut: () => void = () => {}
export function onSignedOut(fn: () => void): void {
  signedOut = fn
}

/** fetch with the access token; on 401 the token is renewed once and the request repeated (S5). */
async function call(url: string, init: RequestInit = {}, extra: Record<string, string> = {}): Promise<Response> {
  let r = await fetch(url, { ...init, headers: await authHeaders(extra) })
  if (r.status === 401) {
    if (await refresh()) r = await fetch(url, { ...init, headers: await authHeaders(extra) })
    if (r.status === 401) signedOut()
  }
  return r
}

async function fail(r: Response): Promise<never> {
  let msg = `${r.status}`
  try {
    const body = await r.json()
    msg = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail ?? body)
  } catch { /* not JSON */ }
  throw new ApiError(r.status, msg)
}

// ETag cache: a poll with an unchanged book answers 304 and we reuse the last body (D28)
const cache = new Map<string, { tag: string; body: unknown }>()

export async function get<T>(path: string): Promise<T> {
  const hit = cache.get(path)
  const r = await call(BASE + path, {}, hit ? { 'If-None-Match': hit.tag } : {})
  if (r.status === 304 && hit) return hit.body as T
  if (!r.ok) return fail(r)
  const body = (await r.json()) as T
  const tag = r.headers.get('ETag')
  if (tag) cache.set(path, { tag, body })
  return body
}

async function send(method: string, path: string, body?: unknown, keepalive = false): Promise<Response> {
  const r = await call(BASE + path, { method, keepalive, body: body === undefined ? undefined : JSON.stringify(body) },
    body === undefined ? {} : { 'Content-Type': 'application/json' })
  if (!r.ok) return fail(r)
  return r
}

/** An audio file of a sentence, with the token (an <audio src> could not send it). */
export const audio = (url: string) => call(url)

export const api = {
  books: () => get<Book[]>('/books'),
  book: (id: string) => get<BookDetail>(`/books/${id}`),
  chapter: (id: string, n: number) => get<Chapter>(`/books/${id}/chapters/${n}`),
  voices: (language?: string | null) => get<Voice[]>('/voices' + (language ? `?language=${language}` : '')),
  credits: () => get<Credit[]>('/credits'),
  setVoices: (id: string, v: { narrator: number; dialogue: number | null; emotions: boolean; from_segment?: string }) =>
    send('PUT', `/books/${id}/voices`, v).then((r) => r.json() as Promise<Book>),
  savePosition: (id: string, segment_id: string, offset_ms: number, keepalive = false) =>
    send('PUT', `/books/${id}/position`, { segment_id, offset_ms: Math.max(0, Math.round(offset_ms)) }, keepalive),
  want: (id: string, segment_id: string) => send('POST', `/books/${id}/priority`, { segment_id }),
  remove: async (id: string) => {
    await send('DELETE', `/books/${id}`)
    for (const k of cache.keys()) if (k.startsWith(`/books/${id}`)) cache.delete(k)
  },
}

/** Upload with progress (fetch has no upload progress). Resolves with the new book. */
export async function upload(file: File, onProgress: (fraction: number) => void): Promise<Book> {
  const auth = await authHeaders()
  return new Promise((resolve, reject) => {
    const x = new XMLHttpRequest()
    x.open('POST', BASE + '/books')
    for (const [k, v] of Object.entries(auth)) x.setRequestHeader(k, v)
    x.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total)
    x.onload = () => {
      if (x.status === 201) return resolve(JSON.parse(x.responseText) as Book)
      let msg = `${x.status}`
      try { msg = JSON.parse(x.responseText).detail } catch { /* not JSON */ }
      reject(new ApiError(x.status, msg))
    }
    x.onerror = () => reject(new ApiError(0, 'нет связи с сервером'))
    const form = new FormData()
    form.append('file', file)
    x.send(form)
  })
}
