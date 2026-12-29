// Polling while a screen is open (docs/web-api.md §6): every `ms` while `active()` says so and the tab is
// visible; stops when the component goes away. A 304 answer costs nothing (ETag in api.ts).
import { onBeforeUnmount, onMounted } from 'vue'

export function usePoll(fn: () => Promise<unknown>, ms: number, active: () => boolean = () => true): void {
  let timer = 0
  let stopped = false
  const loop = async () => {
    if (stopped) return
    if (active() && document.visibilityState === 'visible') {
      try { await fn() } catch { /* next round */ }
    }
    timer = window.setTimeout(loop, ms)
  }
  const onVisible = () => {
    if (document.visibilityState === 'visible') {
      clearTimeout(timer)
      void loop()
    }
  }
  onMounted(() => {
    timer = window.setTimeout(loop, ms)
    document.addEventListener('visibilitychange', onVisible)
  })
  onBeforeUnmount(() => {
    stopped = true
    clearTimeout(timer)
    document.removeEventListener('visibilitychange', onVisible)
  })
}
