<script setup lang="ts">
// Preparation (canvas: Progress): the three stages of the pipeline and each chapter. Polls every 3 s.
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api, ApiError, type BookDetail } from '../api'
import ChapterList from '../components/ChapterList.vue'
import Icon from '../components/Icon.vue'
import { bookState, percent, plural } from '../format'
import { usePoll } from '../poll'

const props = defineProps<{ id: string }>()
const router = useRouter()
const book = ref<BookDetail | null>(null)

async function load() {
  try {
    book.value = await api.book(props.id)
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) return void router.replace('/')
    throw e
  }
  if (book.value.status === 'failed') void router.replace(`/books/${props.id}/failed`)
  else if (!book.value.voices) void router.replace(`/books/${props.id}/setup`)
}
onMounted(load)
usePoll(load, 3000, () => !!book.value && bookState(book.value) !== 'ready')

const stages = computed(() => {
  const b = book.value
  if (!b) return []
  const p = b.progress
  return [
    { t: 'Текст и главы', d: p.chapters ? `${p.chapters} ${plural(p.chapters, ['глава', 'главы', 'глав'])}` : 'извлекаем текст', pct: p.chapters ? 100 : 0 },
    { t: 'Разметка предложений', d: `${p.chapters_annotated} из ${p.chapters} глав`, pct: percent(p.chapters_annotated, p.chapters) },
    { t: 'Озвучивание', d: `${p.segments_ready} из ${p.segments} предложений`, pct: percent(p.segments_ready + p.segments_failed, p.segments) },
  ]
})
const total = computed(() => {
  const s = stages.value
  return s.length ? Math.floor(s[0].pct * 0.05 + s[1].pct * 0.15 + s[2].pct * 0.8) : 0
})
</script>

<template>
  <header class="topbar">
    <RouterLink to="/" class="icon-btn" aria-label="К библиотеке"><Icon name="back" /></RouterLink>
    <h1>Подготовка</h1>
  </header>
  <main v-if="book" class="page narrow">
    <div class="head card">
      <div class="t serif">{{ book.title }}</div>
      <div class="pct" aria-live="polite">{{ total }}%</div>
      <div class="bar big"><i :style="{ width: total + '%' }" /></div>
    </div>

    <ol class="stages">
      <li v-for="s in stages" :key="s.t" :class="{ done: s.pct === 100 }">
        <span class="mark"><Icon v-if="s.pct === 100" name="check" :size="16" /></span>
        <span class="body">
          <span class="st">{{ s.t }}</span>
          <span class="small muted">{{ s.d }}</span>
        </span>
        <span class="small muted">{{ s.pct }}%</span>
      </li>
    </ol>

    <RouterLink v-if="book.progress.segments_ready > 0" :to="`/books/${book.id}`" class="btn primary listen">
      <Icon name="play" fill :size="18" /> Слушать сейчас
    </RouterLink>
    <p v-else class="notice"><Icon name="clock" :size="16" /> Первые предложения появятся через несколько секунд после начала озвучивания.</p>

    <h2 class="h">Главы</h2>
    <ChapterList :book-id="book.id" :chapters="book.chapters" @open="(n) => router.push({ path: `/books/${book!.id}`, query: { ch: n } })" />
  </main>
</template>

<style scoped>
.narrow { max-width: 680px; display: flex; flex-direction: column; gap: 16px; }
.head { padding: 18px; display: flex; flex-direction: column; gap: 8px; }
.head .t { font-size: 20px; font-weight: 600; }
.pct { font-size: 34px; font-weight: 600; color: var(--accent); font-variant-numeric: tabular-nums; }
.bar.big { height: 8px; border-radius: 4px; }
.stages { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 6px; }
.stages li { display: flex; align-items: center; gap: 12px; padding: 10px 12px; background: var(--surface); border-radius: 12px; }
.mark { width: 26px; height: 26px; border-radius: 13px; border: 2px solid var(--border); display: flex; align-items: center; justify-content: center; flex: none; color: #fff; }
.done .mark { background: var(--ok); border-color: var(--ok); }
.body { flex: 1; display: flex; flex-direction: column; }
.st { font-weight: 600; }
.listen { align-self: flex-start; }
.h { font-size: 17px; }
p { margin: 0; }
</style>
