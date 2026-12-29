<script setup lang="ts">
// Voice switch (canvas: VoiceSwitch). PUT /books/{id}/voices with from_segment = the current sentence:
// audio made before stays in the old voice, the rest of the book is voiced again (D15, D27).
import { computed, ref } from 'vue'
import { api, type BookDetail, type Voice } from '../api'
import Sheet from './Sheet.vue'
import VoicePicker from './VoicePicker.vue'

const props = defineProps<{ book: BookDetail; voices: Voice[]; fromSegment: string | null }>()
const emit = defineEmits<{ done: []; close: [] }>()
const narrator = ref<number | null>(props.book.voices?.narrator ?? null)
const dialogue = ref<number | null>(props.book.voices?.dialogue ?? null)
const busy = ref(false)
const error = ref<string | null>(null)
const changed = computed(() => narrator.value !== props.book.voices?.narrator || dialogue.value !== (props.book.voices?.dialogue ?? null))

async function apply() {
  if (narrator.value === null) return
  busy.value = true
  error.value = null
  try {
    const emo = props.voices.find((v) => v.id === narrator.value)?.emotions ?? false
    await api.setVoices(props.book.id, {
      narrator: narrator.value,
      dialogue: dialogue.value === narrator.value ? null : dialogue.value,
      emotions: emo && (props.book.voices?.emotions ?? true),
      ...(props.fromSegment ? { from_segment: props.fromSegment } : {}),
    })
    emit('done')
  } catch (e) {
    error.value = `Не удалось сменить голос: ${(e as Error).message}`
    busy.value = false
  }
}
</script>

<template>
  <Sheet title="Сменить голос" @close="emit('close')">
    <p class="muted small">
      Уже озвученное останется прежним голосом. С текущего предложения книга будет озвучена заново новым голосом —
      это займёт время, пока звучит старый.
    </p>
    <VoicePicker v-model="narrator" :voices="voices" :language="book.language" label="Рассказчик" name="sw-narrator" />
    <div class="gap" />
    <VoicePicker v-model="dialogue" :voices="voices.filter((v) => v.id !== narrator)" :language="book.language"
                 label="Диалоги" name="sw-dialogue" allow-none="Тот же голос, что у рассказчика" />
    <div v-if="error" class="error-box" role="alert">{{ error }}</div>
    <button class="btn primary go" :disabled="!changed || busy || narrator === null" @click="apply">
      {{ busy ? 'Меняем…' : 'Сменить голос' }}
    </button>
  </Sheet>
</template>

<style scoped>
p { margin: 0 0 12px; }
.gap { height: 16px; }
.go { width: 100%; margin-top: 16px; }
.error-box { margin-top: 12px; }
</style>
