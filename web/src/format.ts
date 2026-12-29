// Texts the screens show, derived from the API fields (docs/web-api.md §4 "how the status texts come about").
import type { Book, ChapterSummary, Emotion } from './api'

/** Russian plural: plural(5, ['глава', 'главы', 'глав']) -> 'глав'. */
export function plural(n: number, [one, few, many]: [string, string, string]): string {
  const d = Math.abs(n) % 100
  const u = d % 10
  if (d > 10 && d < 20) return many
  if (u === 1) return one
  if (u >= 2 && u <= 4) return few
  return many
}

/** 492000 -> '08:12'; an hour or more -> '1:02:03'. */
export function clock(ms: number): string {
  const s = Math.max(0, Math.floor(ms / 1000))
  const h = Math.floor(s / 3600)
  const mm = String(Math.floor((s % 3600) / 60)).padStart(2, '0')
  const ss = String(s % 60).padStart(2, '0')
  return h ? `${h}:${mm}:${ss}` : `${mm}:${ss}`
}

export function fileSize(bytes: number): string {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} КБ`
  return `${(bytes / 1024 / 1024).toFixed(1).replace('.', ',')} МБ`
}

export const LANGUAGE: Record<string, string> = { ru: 'рус.', en: 'англ.' }

export const EMOTION: Record<Emotion, string> = {
  neutral: 'нейтрально', joy: 'радость', sadness: 'грусть', surprise: 'удивление', fear: 'страх', anger: 'гнев',
}

export function percent(part: number, whole: number): number {
  return whole > 0 ? Math.floor((100 * part) / whole) : 0
}

export function bookMeta(b: Book): string {
  const parts: string[] = [b.file_type.toUpperCase()]
  if (b.progress.chapters) parts.push(`${b.progress.chapters} ${plural(b.progress.chapters, ['глава', 'главы', 'глав'])}`)
  if (b.language) parts.push(LANGUAGE[b.language])
  return parts.join(' · ')
}

export type BookState = 'failed' | 'reading' | 'choose' | 'queued' | 'voicing' | 'ready'

/** Where a book is, as the library shows it. */
export function bookState(b: Book): BookState {
  if (b.status === 'failed') return 'failed'
  if (!b.language) return 'reading'                 // text not extracted yet
  if (!b.voices) return 'choose'                    // D27: synthesis waits for the voice choice
  const p = b.progress
  const textDone = p.chapters > 0 && p.chapters_annotated === p.chapters
  if (textDone && p.segments > 0 && p.segments_ready + p.segments_failed >= p.segments) return 'ready'
  return p.segments_ready > 0 ? 'voicing' : 'queued'
}

export function bookStatus(b: Book): string {
  switch (bookState(b)) {
    case 'failed': return failureTitle(b.failure?.code ?? null)
    case 'reading': return 'Читаем текст…'
    case 'choose': return 'Выберите голос'
    case 'queued': return 'В очереди на озвучивание'
    case 'voicing': return `Озвучено ${percent(b.progress.segments_ready, b.progress.segments)}% · можно слушать`
    case 'ready': return 'Готова к прослушиванию'
  }
}

/** The screen a book card opens. */
export function bookLink(b: Book): string {
  switch (bookState(b)) {
    case 'failed': return `/books/${b.id}/failed`
    case 'reading':
    case 'choose': return `/books/${b.id}/setup`
    case 'queued': return `/books/${b.id}/progress`
    default: return `/books/${b.id}`
  }
}

export function failureTitle(code: string | null): string {
  switch (code) {
    case 'no_text_layer': return 'В PDF нет текста'
    case 'bad_file': return 'Файл не читается'
    case 'type_not_supported': return 'Формат не поддерживается'
    default: return 'Не удалось подготовить книгу'
  }
}

export function failureText(code: string | null): string {
  switch (code) {
    case 'no_text_layer':
      return 'Похоже, это скан: в файле есть только изображения страниц, без текстового слоя. Распознавание текста (OCR) приложение пока не делает.'
    case 'bad_file':
      return 'Файл повреждён или это не книга в заявленном формате.'
    case 'type_not_supported':
      return 'Поддерживаются только PDF, EPUB и DOCX.'
    default:
      return 'Сервер не смог извлечь текст из файла.'
  }
}

export type ChapterState = 'done' | 'voicing' | 'queued' | 'text'

export function chapterState(c: ChapterSummary): ChapterState {
  if (!c.text_ready) return 'text'
  if (c.segments > 0 && c.segments_ready + c.segments_failed >= c.segments) return 'done'
  return c.segments_ready > 0 ? 'voicing' : 'queued'
}
