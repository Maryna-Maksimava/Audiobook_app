<script setup lang="ts">
// First half of "New book" (canvas: Upload, DesktopNewBook): choose the file and send it. The file goes up
// at once (POST /books); extraction starts on the server while the user chooses the voices (D27).
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { upload } from '../api'
import Icon from '../components/Icon.vue'
import { fileSize } from '../format'
import { ACCEPT, checkFile, takePendingFile } from '../pending'

const router = useRouter()
const file = ref<File | null>(null)
const progress = ref(0)
const busy = ref(false)
const error = ref<string | null>(null)
const dragging = ref(false)

async function send(f: File) {
  error.value = checkFile(f)
  if (error.value) return
  file.value = f
  busy.value = true
  progress.value = 0
  try {
    const book = await upload(f, (x) => (progress.value = x))
    await router.replace(`/books/${book.id}/setup`)
  } catch (e) {
    error.value = (e as Error).message === 'file too large' ? 'Файл больше 100 МБ.' : `Не удалось загрузить: ${(e as Error).message}`
    busy.value = false
  }
}

function onPick(e: Event) {
  const f = (e.target as HTMLInputElement).files?.[0]
  if (f) void send(f)
}

function onDrop(e: DragEvent) {
  dragging.value = false
  const f = e.dataTransfer?.files[0]
  if (f) void send(f)
}

onMounted(() => {
  const f = takePendingFile()
  if (f) void send(f)
})
</script>

<template>
  <header class="topbar">
    <RouterLink to="/" class="icon-btn" aria-label="К библиотеке"><Icon name="back" /></RouterLink>
    <h1>Новая книга</h1>
  </header>
  <main class="page narrow">
    <label class="drop" :class="{ on: dragging, busy }" @dragover.prevent="dragging = true" @dragleave="dragging = false"
           @drop.prevent="onDrop">
      <input type="file" :accept="ACCEPT" class="sr-only" :disabled="busy" @change="onPick">
      <template v-if="!busy">
        <span class="big"><Icon name="upload" :size="28" /></span>
        <span class="t">Выберите файл книги</span>
        <span class="small muted">PDF, EPUB или DOCX, до 100 МБ. Русский или английский.</span>
        <span class="btn primary">Выбрать файл</span>
      </template>
      <template v-else-if="file">
        <span class="big"><Icon name="file" :size="28" /></span>
        <span class="t">{{ file.name }}</span>
        <span class="small muted">{{ fileSize(file.size) }} · загружается {{ Math.round(progress * 100) }}%</span>
        <span class="bar wide" role="progressbar" :aria-valuenow="Math.round(progress * 100)" aria-valuemin="0"
              aria-valuemax="100" aria-label="Загрузка"><i :style="{ width: progress * 100 + '%' }" /></span>
      </template>
    </label>
    <div v-if="error" class="error-box" role="alert">{{ error }}</div>
    <p class="small muted">
      После загрузки сервер извлечёт текст и разобьёт его на главы и предложения. Пока он это делает,
      вы выберете голос. Файл виден только вам.
    </p>
  </main>
</template>

<style scoped>
.narrow { max-width: 640px; display: flex; flex-direction: column; gap: 16px; }
.drop { display: flex; flex-direction: column; align-items: center; gap: 10px; text-align: center; padding: 36px 20px; border: 2px dashed var(--border); border-radius: 18px; background: var(--surface); cursor: pointer; }
.drop.on { border-color: var(--accent); background: var(--mark); }
.drop.busy { cursor: default; }
.drop:focus-within { outline: 2px solid var(--accent); outline-offset: 2px; }
.big { width: 56px; height: 56px; border-radius: 28px; background: var(--chip); display: flex; align-items: center; justify-content: center; color: var(--ink-2); }
.t { font-size: 17px; font-weight: 600; word-break: break-word; }
.wide { width: 100%; max-width: 360px; height: 6px; }
p { margin: 0; }
</style>
