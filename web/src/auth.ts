// Sign-in state (S5, docs/web-api.md §3). The access token (15 min) lives in memory only, so a script that
// reads storage cannot take it. The refresh token is an HttpOnly cookie that only /api/auth receives; with it
// the app gets a new access token when the page loads and when the old one runs out.
import { reactive } from 'vue'

export interface User {
  id: string
  display_name: string | null
  email: string | null
  provider: string | null // null = guest
}
interface Session {
  access_token: string
  expires_in: number
  user: User
}

const AUTH = '/api/auth'
export const session = reactive<{ user: User | null }>({ user: null })

let token: string | null = null
let expiresAt = 0
let pending: Promise<string | null> | null = null

function take(s: Session): string {
  token = s.access_token
  expiresAt = Date.now() + (s.expires_in - 30) * 1000 // renew a little before the end
  session.user = s.user
  return token
}

function clear(): void {
  token = null
  expiresAt = 0
  session.user = null
}

async function post(path: string, body?: unknown, auth = false): Promise<Response> {
  const headers: Record<string, string> = body === undefined ? {} : { 'Content-Type': 'application/json' }
  if (auth && token) headers.Authorization = `Bearer ${token}`
  return fetch(AUTH + path, { method: 'POST', headers, body: body === undefined ? undefined : JSON.stringify(body) })
}

/** A new access token from the refresh cookie; null when not signed in. One request at a time. */
export function refresh(): Promise<string | null> {
  pending ??= post('/refresh')
    .then(async (r) => (r.ok ? take((await r.json()) as Session) : (clear(), null)))
    .finally(() => (pending = null))
  return pending
}

/** A valid access token, renewed when needed; null when not signed in. */
export async function accessToken(): Promise<string | null> {
  if (token && Date.now() < expiresAt) return token
  return refresh()
}

export async function authHeaders(extra: Record<string, string> = {}): Promise<Record<string, string>> {
  const t = await accessToken()
  return t ? { Authorization: `Bearer ${t}`, ...extra } : extra
}

async function signIn(r: Response): Promise<User> {
  if (!r.ok) {
    let msg = `${r.status}`
    try { msg = (await r.json()).detail } catch { /* not JSON */ }
    throw new Error(msg)
  }
  take((await r.json()) as Session)
  return session.user!
}

export const signInGuest = async () => signIn(await post('/guest'))
/** A guest who signs in with Google keeps the books: the guest's token goes along (same user id). */
export const signInGoogle = async (idToken: string) => signIn(await post('/google', { id_token: idToken }, true))

export async function signOut(): Promise<void> {
  try { await post('/logout') } finally { clear() }
}

export async function authConfig(): Promise<{ google_client_id: string | null }> {
  const r = await fetch(AUTH + '/config')
  return r.ok ? r.json() : { google_client_id: null }
}

/** Google Identity Services: load its script and draw its button into `el`. */
export async function googleButton(el: HTMLElement, clientId: string, onToken: (idToken: string) => void): Promise<void> {
  const w = window as unknown as { google?: { accounts: { id: { initialize: (o: object) => void; renderButton: (e: HTMLElement, o: object) => void } } } }
  if (!w.google) {
    await new Promise<void>((resolve, reject) => {
      const s = document.createElement('script')
      s.src = 'https://accounts.google.com/gsi/client'
      s.onload = () => resolve()
      s.onerror = () => reject(new Error('Google не отвечает'))
      document.head.append(s)
    })
  }
  w.google!.accounts.id.initialize({ client_id: clientId, callback: (r: { credential: string }) => onToken(r.credential) })
  w.google!.accounts.id.renderButton(el, { theme: 'outline', size: 'large', shape: 'pill', text: 'signin_with', locale: 'ru', width: 320 })
}
