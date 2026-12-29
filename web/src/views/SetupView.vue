<script setup lang="ts">
// Second half of "New book" (canvas: Upload, DesktopNewBook): what will be read, and the voices.
// "Начать озвучивание" = PUT /books/{id}/voices; synthesis starts only then (D27).
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { api, ApiError, type BookDetail, type Voice } from '../api'
import Icon from '../components/Icon.vue'
import VoicePicker from '../components/VoicePicker.vue'
import { fileSize, LANGUAGE, plural } from '../format'
import { usePoll } from '../poll'

const props = defineProps<{ id: string }>()
const router = useRouter()
const book = ref<BookDetail | null>(null)
const voices = ref<Voice[]>([])
const narrator = ref<number | null>(null)
const dialogue = ref<number | null>(null)
const ownDialogue = ref(false)
const emotions = ref(true)
const busy = ref(false)
const error = ref<string | null>(null)

const reading = computed(() => !book.value?.language)
const canEmote = computed(() => voices.value.find((v) => v.id === narrator.value)?.emotions ?? false)

async function load() {
  try {
    book.value = await api.book(props.id)
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) return void router.replace('/')
    throw e
  }
  if (book.value.status === 'failed') return void router.replace(`/books/${props.id}/failed`)
  if (book.value.voices && !busy.value) return void router.replace(`/books/${props.id}`)
}

watch(() => book.value?.language, async (lang) => {
  if (!lang) return
  voices.value = await api.voices(lang)
  const first = voices.value.find((v) => v.languages.includes(lang))
  if (narrator.value === null && first) narrator.value = first.id
}, { immediate: false })

onMounted(load)
usePoll(load, 2000, () => reading.value || !book.value?.chapters.length)

async function start() {
  if (narrator.value === null) return
  busy.value = true
  error.value = null
  try {
    await api.setVoices(props.id, {
      narrator: narrator.value,
      dialogue: ownDialogue.value ? dialogue.value : null,
      emotions: canEmote.value && emotions.value,
    })
    await router.replace(`/books/${props.id}`)
  } catch (e) {
    error.value = `Не удалось начать: ${(e as Error).message}`
    busy.value = false
  }
}
</script>

<template>
  <header class="topbar">
    <RouterLink to="/" class="icon-btn" aria-label="К библиотеке"><Icon name="back" /></RouterLink>
    <h1>Новая книга</h1>
  </header>
  <main v-if="book" class="page cols">
    <section class="left">
      <div class="file card">
        <span class="ic"><Icon name="file" /></span>
        <span class="body">
          <span class="t">{{ book.title }}</span>
          <span class="small muted">
            {{ book.file_type.toUpperCase() }} · {{ fileSize(book.file_size) }}<template v-if="book.language"> · {{ LANGUAGE[book.language] }}</template>
          </span>
        </span>
      </div>

      <h2 class="h">Что будет прочитано</h2>
      <p v-if="reading" class="notice" aria-live="polite"><Icon name="clock" :size="16" /> Сервер извлекает текст и ищет главы…</p>
      <template v-else>
        <p class="small muted">
          {{ book.chapters.length }} {{ plural(book.chapters.length, ['глава', 'главы', 'глав']) }}.
          Проверьте, что текст извлечён правильно — особенно для PDF.
        </p>
        <ol class="chapters">
          <li v-for="c in book.chapters" :key="c.position">
            <span class="t">{{ c.title }}</span>
            <span v-if="c.first_line" class="small muted line">{{ c.first_line }}</span>
          </li>
        </ol>
      </template>
    </section>

    <section class="right">
      <VoicePicker v-model="narrator" :voices="voices" :language="book.language" label="Голос рассказчика" name="narrator" />
      <p v-if="!voices.length && !reading" class="muted">Нет голосов для этого языка.</p>

      <label class="switch">
        <span>
          <span class="t">Отдельный голос для диалогов</span>
          <span class="small muted d">Реплики персонажей читает другой голос</span>
        </span>
        <input v-model="ownDialogue" type="checkbox" role="switch">
      </label>
      <VoicePicker v-if="ownDialogue" v-model="dialogue" :voices="voices.filter((v) => v.id !== narrator)"
                   :language="book.language" label="Голос диалогов" name="dialogue" />

      <label class="switch" :class="{ dis: !canEmote }">
        <span>
          <span class="t">Читать с эмоциями</span>
          <span class="small muted d">{{ canEmote ? 'Голос меняет интонацию по эмоции предложения' : 'Этот голос не передаёт эмоции' }}</span>
        </span>
        <input v-model="emotions" type="checkbox" role="switch" :disabled="!canEmote">
      </label>

      <div v-if="error" class="error-box" role="alert">{{ error }}</div>
      <button class="btn primary go" :disabled="busy || reading || narrator === null || (ownDialogue && dialogue === null)"
              @click="start">
        {{ busy ? 'Запускаем…' : 'Начать озвучивание' }}
      </button>
      <p class="small muted">Все голоса синтезированы нейросетью. Слушать можно, как только готовы первые предложения.</p>
    </section>
  </main>
</template>

<style scoped>
.cols { display: flex; flex-direction: column; gap: 24px; }
.left, .right { display: flex; flex-direction: column; gap: 12px; min-width: 0; }
.file { display: flex; align-items: center; gap: 12px; padding: 14px; }
.ic { width: 44px; height: 44px; border-radius: 10px; background: var(--chip); display: flex; align-items: center; justify-content: center; flex: none; }
.body { display: flex; flex-direction: column; min-width: 0; }
.t { font-weight: 600; }
.h { font-size: 17px; margin-top: 8px; }
p { margin: 0; }
.chapters { margin: 0; padding: 0 0 0 22px; display: flex; flex-direction: column; gap: 10px; max-height: 420px; overflow-y: auto; }
.chapters li { padding-left: 4px; }
.line { display: block; font-family: var(--serif); font-size: 14px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.t, .d { display: block; }
.dis { opacity: .6; }
.go { width: 100%; min-height: 52px; font-size: 16px; }
@media (min-width: 1100px) {
  .cols { flex-direction: row; align-items: flex-start; }
  .left { flex: 1 1 0; position: sticky; top: 16px; }
  .right { flex: 1.2 1 0; }
}
</style>
