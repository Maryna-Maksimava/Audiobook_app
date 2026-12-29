// Who is using the app. Until S5 (sign-in) the browser makes up a guest id once and keeps it; the books
// belong to that id. After S5 the id comes from the token and this file goes away.
const KEY = 'ab.user'

export function userId(): string {
  let id = localStorage.getItem(KEY)
  if (!id) {
    id = uuid4()
    localStorage.setItem(KEY, id)
  }
  return id
}

// crypto.randomUUID exists only on https and localhost; the app may be opened over plain http on the LAN
function uuid4(): string {
  const b = crypto.getRandomValues(new Uint8Array(16))
  b[6] = (b[6] & 0x0f) | 0x40
  b[8] = (b[8] & 0x3f) | 0x80
  const h = [...b].map((x) => x.toString(16).padStart(2, '0')).join('')
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`
}
