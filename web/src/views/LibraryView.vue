<script setup lang="ts">
// Library (canvas: Library, DesktopLibrary). Polls GET /books every 5 s while a book is not finished.
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api, type Book } from '../api'
import BookCard from '../components/BookCard.vue'
import Icon from '../components/Icon.vue'
import { bookState, percent, plural } from '../format'
import { checkFile, setPendingFile } from '../pending'
import { usePoll } from '../poll'

const TINTS = ['#DCE8E2', '#E8E0D2', '#D9E3EA', '#EADCD6', '#E3E0EA']
const router = useRouter()
const books = ref<Book[] | null>(null)
const error = ref<string | null>(null)
const dragging = ref(false)

async function load() {
  try {
    books.value = await api.books()
    error.value = null
  } catch {
    error.value = 'Сервер не отвечает. Проверьте, что приложение запущено (make up).'
  }
}
onMounted(load)
usePoll(load, 5000, () => !!books.value?.some((b) => !['ready', 'failed'].includes(bookState(b))))

// "Продолжить": the book listened to last
const current = computed(() => {
  const withPos = (books.value ?? []).filter((b) => b.position && b.status !== 'failed')
  withPos.sort((a, b) => b.position!.updated_at.localeCompare(a.position!.updated_at))
  return withPos[0] ?? null
})

function bookStatusShort(b: Book): string {
  return bookState(b) === 'ready' ? 'озвучена' : `озвучено ${percent(b.progress.segments_ready, b.progress.segments)}%`
}

function onDrop(e: DragEvent) {
  dragging.value = false
  const f = e.dataTransfer?.files[0]
  if (!f) return
  const msg = checkFile(f)
  if (msg) {
    error.value = msg
    return
  }
  setPendingFile(f)
  void router.push('/new')
}
</script>

<template>
  <header class="topbar">
    <h1>Мои книги</h1>
    <RouterLink to="/new" class="btn dark wide-only"><Icon name="plus" :size="18" /> Загрузить книгу</RouterLink>
    <RouterLink to="/about" class="avatar" aria-label="Профиль и о проекте">Г</RouterLink>
  </header>

  <main class="page">
    <p v-if="books" class="muted count">
      {{ books.length }} {{ plural(books.length, ['книга', 'книги', 'книг']) }} · видны только вам
    </p>
    <div v-if="error" class="error-box" role="alert">{{ error }}</div>

    <RouterLink v-if="current" :to="`/books/${current.id}`" class="continue">
      <span class="play"><Icon name="play" fill /></span>
      <span class="text">
        <span class="small">Продолжить</span>
        <span class="t">{{ current.title }}</span>
        <span class="small">Глава {{ current.position!.chapter + 1 }} · {{ bookStatusShort(current) }}</span>
      </span>
    </RouterLink>

    <div class="drop wide-only" :class="{ on: dragging }" @dragover.prevent="dragging = true"
         @dragleave="dragging = false" @drop.prevent="onDrop">
      <Icon name="upload" />
      <span>Перетащите сюда PDF, EPUB или DOCX до 100 МБ, или <RouterLink to="/new" class="link">выберите файл</RouterLink></span>
    </div>

    <ul v-if="books?.length" class="grid">
      <li v-for="(b, i) in books" :key="b.id"><BookCard :book="b" :tint="TINTS[i % TINTS.length]" /></li>
    </ul>
    <div v-else-if="books" class="empty card">
      <h2 class="serif">Здесь появятся ваши книги</h2>
      <p class="muted">Загрузите книгу в PDF, EPUB или DOCX — сервер разобьёт её на главы и предложения и озвучит синтезированными голосами.</p>
      <RouterLink to="/new" class="btn primary">Загрузить первую книгу</RouterLink>
    </div>

    <footer class="small muted foot">
      Голоса синтезированы нейросетью. Файлы и аудио хранятся только на этом сервере.
    </footer>
  </main>

  <RouterLink to="/new" class="fab phone-only"><Icon name="plus" :size="20" /> Загрузить книгу</RouterLink>
</template>

<style scoped>
.avatar { width: 44px; height: 44px; border-radius: 22px; background: var(--line); color: var(--ink-2); font-weight: 600; display: flex; align-items: center; justify-content: center; flex: none; }
.count { margin: 4px 8px 12px; font-size: 14px; }
.continue { display: flex; align-items: center; gap: 14px; padding: 16px; border-radius: 16px; background: var(--accent); color: #fff; margin-bottom: 16px; }
.continue .play { width: 48px; height: 48px; border-radius: 24px; background: #fff; color: var(--accent); display: flex; align-items: center; justify-content: center; flex: none; }
.continue .text { display: flex; flex-direction: column; min-width: 0; }
.continue .t { font-size: 16px; font-weight: 600; }
.continue .small { opacity: .9; }
.grid { list-style: none; margin: 0; padding: 0; display: grid; gap: 8px; grid-template-columns: 1fr; }
.drop { display: flex; align-items: center; gap: 12px; padding: 20px; margin-bottom: 16px; border: 2px dashed var(--border); border-radius: 16px; color: var(--ink-2); }
.drop.on { border-color: var(--accent); background: var(--mark); }
.link { color: var(--accent); text-decoration: underline; }
.empty { padding: 24px; display: flex; flex-direction: column; gap: 12px; align-items: flex-start; }
.empty h2 { font-size: 22px; }
.empty p { margin: 0; }
.foot { margin: 24px 8px 0; }
.fab { position: fixed; right: 20px; bottom: 28px; height: 56px; padding: 0 22px 0 18px; border-radius: 28px; background: var(--ink); color: #fff; display: flex; align-items: center; gap: 10px; font-weight: 600; box-shadow: 0 6px 20px rgba(31, 29, 26, .25); }
.wide-only { display: none; }
@media (min-width: 700px) {
  .wide-only { display: flex; }
  .phone-only { display: none; }
  .grid { grid-template-columns: repeat(2, 1fr); gap: 12px; }
}
@media (min-width: 1100px) {
  .grid { grid-template-columns: repeat(3, 1fr); }
}
</style>
