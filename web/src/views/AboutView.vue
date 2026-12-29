<script setup lang="ts">
// About (canvas: About): who is signed in, that the voices are synthetic, how the data is kept, credits.
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api, type Credit } from '../api'
import { authConfig, googleButton, session, signInGoogle, signOut } from '../auth'
import Icon from '../components/Icon.vue'
import Sheet from '../components/Sheet.vue'

const router = useRouter()
const credits = ref<Credit[]>([])
const guest = computed(() => !session.user?.provider)
const name = computed(() => session.user?.display_name || (guest.value ? 'Гость' : session.user?.email || 'Вы'))
const confirmOut = ref(false)
const googleEl = ref<HTMLElement>()
const error = ref('')

onMounted(async () => {
  try { credits.value = await api.credits() } catch { /* shown without the model rows */ }
  // a guest can attach a Google account here and keep the books (same user id)
  const { google_client_id } = await authConfig()
  if (guest.value && google_client_id && googleEl.value) {
    googleButton(googleEl.value, google_client_id, async (t) => {
      try { await signInGoogle(t) } catch (e) { error.value = (e as Error).message }
    }).catch(() => {})
  }
})

async function out() {
  await signOut()
  router.replace('/signin')
}

const FIXED: Credit[] = [
  { name: 'ruBert-base', role: 'распознавание эмоций (дообучена на CEDR)', licence: 'Apache-2.0', attribution: 'SberDevices / ai-forever (huggingface.co/ai-forever/ruBert-base)' },
  { name: 'CEDR', role: 'данные для обучения эмоций', licence: 'Apache-2.0', attribution: 'Sboev, Naumov, Rybka, 2021 (github.com/sag111/CEDR)' },
  { name: 'Inter', role: 'шрифт интерфейса', licence: 'SIL OFL 1.1', attribution: 'Rasmus Andersson' },
  { name: 'Literata', role: 'шрифт текста книги', licence: 'SIL OFL 1.1', attribution: 'TypeTogether для Google' },
  { name: 'Vue', role: 'веб-интерфейс', licence: 'MIT', attribution: 'Evan You и участники' },
]
const ROLE: Record<string, string> = { 'speech synthesis': 'синтез речи' }
</script>

<template>
  <header class="topbar">
    <RouterLink to="/" class="icon-btn" aria-label="К библиотеке"><Icon name="back" /></RouterLink>
    <h1>О проекте</h1>
  </header>
  <main class="page narrow">
    <section v-if="session.user" class="card box">
      <div class="me">
        <span class="avatar">{{ name.slice(0, 1).toUpperCase() }}</span>
        <span>
          <span class="t">{{ name }}</span>
          <span class="small muted">{{ guest ? 'Гостевой вход: книги привязаны к этому браузеру' : session.user?.email }}</span>
        </span>
        <button class="btn" type="button" @click="guest ? (confirmOut = true) : out()">Выйти</button>
      </div>
      <template v-if="guest">
        <div ref="googleEl" />
        <p class="small muted">Войдите через Google, чтобы книги не потерялись: они останутся у вас.</p>
      </template>
      <p v-if="error" class="small bad">{{ error }}</p>
    </section>
    <Sheet v-if="confirmOut" title="Выйти из гостевого входа?" @close="confirmOut = false">
      <p>У гостя нет пароля: после выхода вернуться к этим книгам будет нельзя.</p>
      <div class="row">
        <button class="btn" type="button" @click="confirmOut = false">Остаться</button>
        <button class="btn danger" type="button" @click="out">Выйти</button>
      </div>
    </Sheet>

    <section class="card box">
      <h2>Голоса</h2>
      <p>Все голоса в приложении синтезированы нейросетью. Это не записи живых чтецов.</p>
    </section>

    <section class="card box">
      <h2>Ваши данные</h2>
      <ul>
        <li>Файлы книг, текст и аудио хранятся только на сервере, где установлено приложение.</li>
        <li>Книги видны только вам.</li>
        <li>При удалении книги удаляются файл, текст и аудио.</li>
      </ul>
    </section>

    <section class="card box">
      <h2>Что использовано</h2>
      <table>
        <thead><tr><th>Что</th><th>Для чего</th><th>Лицензия</th></tr></thead>
        <tbody>
          <tr v-for="c in [...credits, ...FIXED]" :key="c.name">
            <td><span class="t">{{ c.name }}</span><span class="small muted d">{{ c.attribution }}</span></td>
            <td>{{ ROLE[c.role] ?? c.role }}</td>
            <td>{{ c.licence }}</td>
          </tr>
        </tbody>
      </table>
    </section>
    <p class="small muted">Учебный проект: дипломная работа и курсы «Базы данных» и «Микросервисы».</p>
  </main>
</template>

<style scoped>
.narrow { max-width: 680px; display: flex; flex-direction: column; gap: 12px; }
.box { padding: 18px; display: flex; flex-direction: column; gap: 10px; }
.me { display: flex; align-items: center; gap: 12px; }
.me > span:nth-child(2) { display: flex; flex-direction: column; flex: 1; min-width: 0; }
.row { display: flex; gap: 8px; justify-content: flex-end; margin-top: 12px; }
.bad { color: var(--bad); }
.avatar { width: 48px; height: 48px; border-radius: 24px; background: var(--line); color: var(--ink-2); font-weight: 600; display: flex; align-items: center; justify-content: center; }
.t { font-weight: 600; }
.d { display: block; }
h2 { font-size: 17px; }
p { margin: 0; }
ul { margin: 0; padding-left: 20px; display: flex; flex-direction: column; gap: 4px; }
table { border-collapse: collapse; width: 100%; font-size: 14px; }
th { text-align: left; font-weight: 600; color: var(--muted); font-size: 13px; padding: 0 8px 6px 0; }
td { padding: 8px 8px 8px 0; border-top: 1px solid var(--line); vertical-align: top; }
</style>
