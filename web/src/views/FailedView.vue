<script setup lang="ts">
// Failed book (canvas: BookFailed): why, what to do, delete (DELETE /books/{id}, cannot be undone).
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api, ApiError, type BookDetail } from '../api'
import Icon from '../components/Icon.vue'
import Sheet from '../components/Sheet.vue'
import { failureText, failureTitle, fileSize, plural } from '../format'

const props = defineProps<{ id: string }>()
const router = useRouter()
const book = ref<BookDetail | null>(null)
const confirm = ref(false)
const busy = ref(false)
const error = ref<string | null>(null)

onMounted(async () => {
  try {
    book.value = await api.book(props.id)
    if (book.value.status !== 'failed') void router.replace(`/books/${props.id}`)
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) void router.replace('/')
  }
})

async function remove() {
  busy.value = true
  try {
    await api.remove(props.id)
    await router.replace('/')
  } catch (e) {
    error.value = `Не удалось удалить: ${(e as Error).message}`
    busy.value = false
  }
}
</script>

<template>
  <header class="topbar">
    <RouterLink to="/" class="icon-btn" aria-label="К библиотеке"><Icon name="back" /></RouterLink>
    <h1>Книга не готова</h1>
  </header>
  <main v-if="book" class="page narrow">
    <div class="file card">
      <span class="ic"><Icon name="alert" /></span>
      <span class="body">
        <span class="t">{{ book.title }}</span>
        <span class="small muted">{{ book.file_type.toUpperCase() }} · {{ fileSize(book.file_size) }}</span>
      </span>
    </div>
    <section class="card box">
      <h2>{{ failureTitle(book.failure?.code ?? null) }}</h2>
      <p>{{ failureText(book.failure?.code ?? null) }}</p>
      <p v-if="book.failure" class="small muted">
        Сервер пробовал {{ book.failure.attempts }} {{ plural(book.failure.attempts, ['раз', 'раза', 'раз']) }}<template v-if="book.failure.attempts === 1">: ошибка постоянная, повтор не поможет</template>.
      </p>
    </section>
    <section class="card box">
      <h2>Что можно сделать</h2>
      <ul>
        <li>Загрузить ту же книгу в EPUB или DOCX — из них текст извлекается надёжнее всего.</li>
        <li v-if="book.failure?.code === 'no_text_layer'">Распознать PDF в программе с OCR и загрузить результат.</li>
        <li>Проверить, что файл открывается на компьютере.</li>
      </ul>
      <RouterLink to="/new" class="btn primary">Загрузить другой файл</RouterLink>
    </section>
    <button class="btn danger del" @click="confirm = true"><Icon name="trash" :size="18" /> Удалить книгу</button>
  </main>

  <Sheet v-if="confirm" title="Удалить книгу?" @close="confirm = false">
    <p>Файл, извлечённый текст и аудио будут удалены с сервера. Отменить это нельзя.</p>
    <div v-if="error" class="error-box" role="alert">{{ error }}</div>
    <div class="actions">
      <button class="btn" @click="confirm = false">Отмена</button>
      <button class="btn danger" :disabled="busy" @click="remove">{{ busy ? 'Удаляем…' : 'Удалить' }}</button>
    </div>
  </Sheet>
</template>

<style scoped>
.narrow { max-width: 640px; display: flex; flex-direction: column; gap: 12px; }
.file { display: flex; align-items: center; gap: 12px; padding: 14px; }
.ic { width: 44px; height: 44px; border-radius: 10px; background: #F6E3DF; color: var(--bad); display: flex; align-items: center; justify-content: center; flex: none; }
.body { display: flex; flex-direction: column; min-width: 0; }
.t { font-weight: 600; word-break: break-word; }
.box { padding: 18px; display: flex; flex-direction: column; gap: 10px; align-items: flex-start; }
h2 { font-size: 17px; }
p { margin: 0; }
ul { margin: 0; padding-left: 20px; display: flex; flex-direction: column; gap: 6px; }
.del { align-self: flex-start; }
.actions { display: flex; gap: 8px; justify-content: flex-end; margin-top: 16px; }
</style>
