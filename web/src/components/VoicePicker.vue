<script setup lang="ts">
// A group of voice cards as radio buttons. Voices that do not speak the book's language are shown but cannot
// be chosen (canvas: VoiceSwitch, the English-only voice). Samples play when the server has one (S4b-4).
import { onBeforeUnmount, ref } from 'vue'
import type { Voice } from '../api'
import { userId } from '../user'
import Icon from './Icon.vue'

const props = defineProps<{ voices: Voice[]; language: string | null; label: string; name: string; allowNone?: string }>()
const model = defineModel<number | null>({ required: true })

const playing = ref<number | null>(null)
let audio: HTMLAudioElement | null = null

function speaks(v: Voice) {
  return !props.language || v.languages.includes(props.language)
}

async function sample(v: Voice) {
  audio?.pause()
  if (playing.value === v.id || !v.sample_url) {
    playing.value = null
    return
  }
  playing.value = v.id
  try {
    const r = await fetch(v.sample_url, { headers: { 'X-User-Id': userId() } })
    audio = new Audio(URL.createObjectURL(await r.blob()))
    audio.onended = () => (playing.value = null)
    await audio.play()
  } catch {
    playing.value = null
  }
}
onBeforeUnmount(() => audio?.pause())
</script>

<template>
  <fieldset class="voices">
    <legend>{{ label }}</legend>
    <label v-if="allowNone" class="voice card" :class="{ on: model === null }">
      <input type="radio" :name="name" :checked="model === null" class="sr-only" @change="model = null">
      <span class="avatar">=</span>
      <span class="body"><span class="t">{{ allowNone }}</span></span>
    </label>
    <label v-for="v in voices" :key="v.id" class="voice card" :class="{ on: model === v.id, off: !speaks(v) }">
      <input type="radio" :name="name" :value="v.id" :checked="model === v.id" :disabled="!speaks(v)" class="sr-only"
             @change="model = v.id">
      <span class="avatar">{{ v.name[0] }}</span>
      <span class="body">
        <span class="t">{{ v.name }}</span>
        <span class="small muted">
          {{ v.class === 'expressive' ? 'выразительный' : 'быстрый' }}<template v-if="v.emotions"> · передаёт эмоции</template>
          <template v-if="!speaks(v)"> · не читает на языке книги</template>
        </span>
      </span>
      <button v-if="v.sample_url" type="button" class="icon-btn" :aria-label="`Образец голоса ${v.name}`"
              @click.prevent="sample(v)">
        <Icon :name="playing === v.id ? 'pause' : 'play'" fill :size="18" />
      </button>
    </label>
  </fieldset>
</template>

<style scoped>
.voices { border: 0; padding: 0; margin: 0; display: grid; gap: 8px; grid-template-columns: 1fr; }
legend { font-weight: 600; margin-bottom: 8px; padding: 0; }
.voice { display: flex; align-items: center; gap: 12px; padding: 10px 12px; border: 2px solid transparent; cursor: pointer; min-height: 64px; }
.voice.on { border-color: var(--accent); }
.voice.off { opacity: .55; cursor: not-allowed; }
.voice:focus-within { outline: 2px solid var(--accent); outline-offset: 2px; }
.avatar { width: 40px; height: 40px; border-radius: 20px; background: var(--chip); display: flex; align-items: center; justify-content: center; font-weight: 600; color: var(--ink-2); flex: none; }
.body { flex: 1; min-width: 0; display: flex; flex-direction: column; }
.t { font-weight: 600; }
@media (min-width: 700px) {
  .voices { grid-template-columns: repeat(2, 1fr); }
  legend { grid-column: 1 / -1; }
}
</style>
