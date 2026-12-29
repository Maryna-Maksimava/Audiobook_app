<script setup lang="ts">
// The text of one chapter as paragraphs of sentences. Its own component so that it renders again only when
// the sentence or the chapter changes, not on every tick of the playback time.
import { computed } from 'vue'
import type { Segment } from '../api'
import { paragraphs } from '../player/timeline'

const props = defineProps<{ segs: Segment[]; index: number; waiting: boolean }>()
const emit = defineEmits<{ pick: [i: number] }>()

const paras = computed(() => {
  const at = new Map(props.segs.map((s, i) => [s.id, i]))
  return paragraphs(props.segs).map((p) => ({ n: p.n, items: p.segs.map((s) => ({ s, i: at.get(s.id)! })) }))
})

function title(s: Segment) {
  if (s.failed) return 'Не удалось озвучить — пропускается'
  if (!s.audio) return 'Ещё озвучивается — нажмите, чтобы озвучить первым'
  return undefined
}
</script>

<template>
  <p v-for="p in paras" :key="p.n" class="para">
    <template v-for="{ s, i } in p.items" :key="s.id">
      <span class="s" :class="{ cur: i === index, pending: !s.audio && !s.failed, failed: s.failed, wait: i === index && waiting }"
            :aria-current="i === index ? 'true' : undefined" :title="title(s)" @click="emit('pick', i)">{{ s.text }}</span>{{ ' ' }}
    </template>
  </p>
</template>

<style scoped>
.para { margin: 0 0 14px; font-family: var(--serif); font-size: 19px; line-height: 1.62; }
.s { border-radius: 4px; padding: 1px 0; cursor: pointer; box-decoration-break: clone; -webkit-box-decoration-break: clone; }
.s:hover { background: var(--chip); }
.s.cur { background: var(--mark); color: #10171A; }
.s.pending { color: var(--muted); text-decoration: underline dashed var(--pending); text-underline-offset: 4px; }
.s.failed { color: var(--muted); text-decoration: line-through; }
.s.wait { animation: pulse 1.2s ease-in-out infinite; }
@keyframes pulse { 50% { background: var(--accent-soft); } }
@media (min-width: 700px) {
  .para { font-size: 20px; line-height: 1.7; }
}
</style>
