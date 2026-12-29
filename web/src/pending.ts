// A file dropped on the library page, handed to the upload screen.
let file: File | null = null

export function setPendingFile(f: File): void {
  file = f
}

export function takePendingFile(): File | null {
  const f = file
  file = null
  return f
}

export const ACCEPT = '.pdf,.epub,.docx,application/pdf,application/epub+zip,application/vnd.openxmlformats-officedocument.wordprocessingml.document'
export const MAX_BYTES = 100 * 1024 * 1024 // NFR-5, same limit as library

/** Russian message when a file cannot be uploaded, or null. */
export function checkFile(f: File): string | null {
  const ext = f.name.split('.').pop()?.toLowerCase()
  if (!ext || !['pdf', 'epub', 'docx'].includes(ext)) return 'Подходят только файлы PDF, EPUB и DOCX.'
  if (f.size > MAX_BYTES) return 'Файл больше 100 МБ.'
  if (f.size === 0) return 'Файл пустой.'
  return null
}
