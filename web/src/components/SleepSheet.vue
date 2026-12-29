<script setup lang="ts">
// Sleep timer (canvas: SleepTimer). Runs in the browser only; no server call.
import { computed, ref } from 'vue'
import { clock } from '../format'
import type { Sleep } from '../player/engine'
import Sheet from './Sheet.vue'

const props = defineProps<{ sleep: Sleep; now: number }>()
const emit = defineEmits<{ set: [s: Sleep]; close: [] }>()
const fade = ref(props.sleep.kind === 'off' ? true : props.sleep.fade)

const OPTIONS: { label: string; min: number | 'chapter' | 0 }[] = [
  { label: 'Выключен', min: 0 }, { label: '15 минут', min: 15 }, { label: '30 минут', min: 30 },
  { label: '45 минут', min: 45 }, { label: '1 час', min: 60 }, { label: 'До конца главы', min: 'chapter' },
]
const left = computed(() => (props.sleep.kind === 'time' ? clock(props.sleep.endsAt - props.now) : null))

function pick(min: number | 'chapter') {
  if (min === 0) emit('set', { kind: 'off' })
  else if (min === 'chapter') emit('set', { kind: 'chapter', fade: fade.value })
  else emit('set', { kind: 'time', endsAt: Date.now() + min * 60000, fade: fade.value })
  emit('close')
}
</script>

<template>
  <Sheet title="Таймер сна" @close="emit('close')">
    <p v-if="left" class="muted">Остановится через <b>{{ left }}</b></p>
    <p v-else-if="sleep.kind === 'chapter'" class="muted">Остановится в конце главы</p>
    <div class="opts" role="radiogroup" aria-label="Когда остановить">
      <button v-for="o in OPTIONS" :key="o.label" class="opt" role="radio"
              :aria-checked="(o.min === 0 && sleep.kind === 'off') || (o.min === 'chapter' && sleep.kind === 'chapter')"
              @click="pick(o.min)">{{ o.label }}</button>
    </div>
    <label class="switch">
      <span>Плавно убавить звук в последнюю минуту</span>
      <input v-model="fade" type="checkbox" role="switch">
    </label>
  </Sheet>
</template>

<style scoped>
p { margin: 0 0 12px; }
.opts { display: flex; flex-direction: column; gap: 4px; margin-bottom: 8px; }
.opt { min-height: 48px; text-align: left; padding: 0 14px; border-radius: 12px; border: 0; background: var(--chip); cursor: pointer; font-size: 16px; }
.opt[aria-checked='true'] { background: var(--mark); font-weight: 600; }
</style>
