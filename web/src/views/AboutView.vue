<script setup lang="ts">
// About (canvas: About): who is signed in, that the voices are synthetic, how the data is kept, credits.
// Until S5 there is no sign-in: the user is a guest id kept in this browser.
import { onMounted, ref } from 'vue'
import { api, type Credit } from '../api'
import Icon from '../components/Icon.vue'
import { userId } from '../user'

const credits = ref<Credit[]>([])
const id = userId()

onMounted(async () => {
  try { credits.value = await api.credits() } catch { /* shown without the model rows */ }
})

const FIXED: Credit[] = [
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
    <section class="card box">
      <div class="me">
        <span class="avatar">Г</span>
        <span>
          <span class="t">Гость</span>
          <span class="small muted">Книги привязаны к этому браузеру · {{ id.slice(0, 8) }}</span>
        </span>
      </div>
      <p class="small muted">Вход через Google появится позже. Пока не очищайте данные сайта в браузере — иначе книги станут недоступны.</p>
    </section>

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
.me > span:last-child { display: flex; flex-direction: column; }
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
