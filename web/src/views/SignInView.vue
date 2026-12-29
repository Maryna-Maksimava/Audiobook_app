<script setup lang="ts">
// Sign-in (canvas: SignIn; D6, D29). Google when the server has a client id, and always a guest button.
// A guest who signs in with Google later keeps the books (same user id).
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { authConfig, googleButton, signInGoogle, signInGuest } from '../auth'
import Icon from '../components/Icon.vue'

const route = useRoute()
const router = useRouter()
const googleEl = ref<HTMLElement>()
const hasGoogle = ref(false)
const busy = ref(false)
const error = ref('')

function next() {
  const n = typeof route.query.next === 'string' && route.query.next.startsWith('/') ? route.query.next : '/'
  router.replace(n)
}

async function run(fn: () => Promise<unknown>) {
  busy.value = true
  error.value = ''
  try {
    await fn()
    next()
  } catch (e) {
    error.value = `Не удалось войти: ${(e as Error).message}`
  } finally {
    busy.value = false
  }
}

onMounted(async () => {
  const { google_client_id } = await authConfig()
  if (!google_client_id) return
  hasGoogle.value = true
  try {
    await googleButton(googleEl.value!, google_client_id, (t) => run(() => signInGoogle(t)))
  } catch {
    hasGoogle.value = false // Google unreachable: the guest button still works
  }
})
</script>

<template>
  <main class="signin">
    <div class="logo" aria-hidden="true">
      <svg width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 18v-6a9 9 0 0 1 18 0v6" /><path d="M21 19a2 2 0 0 1-2 2h-1v-6h3v4zM3 19a2 2 0 0 0 2 2h1v-6H3v4z" /></svg>
    </div>
    <h1>Ваши книги — вслух</h1>
    <p class="lead">Загрузите PDF, EPUB или DOCX. Сервер озвучит книгу разными голосами, а текст будет подсвечиваться по ходу чтения.</p>
    <ul>
      <li><Icon name="check" /><span>Слушать можно, пока книга ещё готовится</span></li>
      <li><Icon name="check" /><span>Рассказчик и диалоги звучат разными голосами</span></li>
      <li><Icon name="check" /><span>Файлы остаются на вашем сервере</span></li>
    </ul>
    <div class="grow" />
    <div v-show="hasGoogle" ref="googleEl" class="google" />
    <button class="btn guest" :class="{ primary: !hasGoogle }" type="button" :disabled="busy" @click="run(signInGuest)">
      Попробовать без входа
    </button>
    <p v-if="error" class="error-box" role="alert">{{ error }}</p>
    <p class="note">
      {{ hasGoogle ? 'Гостевые книги сохранятся, если потом войти через Google.' : 'Вход через Google включает администратор сервера; гостевые книги сохранятся, если потом войти через Google.' }}
    </p>
    <p class="note">
      Мы получаем только имя и почту. Без рекламы и слежки; книги не используются для обучения моделей.
      <RouterLink to="/about">О проекте</RouterLink>
    </p>
  </main>
</template>

<style scoped>
.signin { min-height: 100dvh; box-sizing: border-box; max-width: 440px; margin: 0 auto; padding: 72px 28px 36px; display: flex; flex-direction: column; }
.logo { width: 64px; height: 64px; border-radius: 18px; background: var(--accent); color: #fff; display: flex; align-items: center; justify-content: center; }
h1 { margin: 28px 0 12px; font-family: var(--serif); font-size: 34px; line-height: 1.2; font-weight: 600; }
.lead { margin: 0; font-size: 16px; line-height: 1.5; color: var(--ink-2); }
ul { list-style: none; margin: 32px 0 0; padding: 0; display: flex; flex-direction: column; gap: 16px; font-size: 15px; }
li { display: flex; gap: 12px; align-items: flex-start; }
li :deep(svg) { flex: none; color: var(--accent); }
.grow { flex: 1; min-height: 32px; }
.google { display: flex; justify-content: center; min-height: 44px; }
.guest { margin-top: 10px; height: 52px; border-radius: 26px; font-size: 16px; font-weight: 600; }
.guest:not(.primary) { border-color: transparent; background: none; color: var(--accent); }
.note { margin: 10px 0 0; font-size: 12px; line-height: 1.5; color: var(--muted); text-align: center; }
.note a { text-decoration: underline; }
</style>
