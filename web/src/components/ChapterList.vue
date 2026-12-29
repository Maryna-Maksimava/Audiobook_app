<script setup lang="ts">
// Chapters with their state (canvas: Chapters sheet, DesktopPlayer sidebar, Progress). A ring shows how much
// of the chapter has audio. "Озвучить раньше" moves the chapter to the front of the queue (POST /priority).
import { ref } from 'vue'
import { api, type ChapterSummary } from '../api'
import { chapterState, clock, percent, plural } from '../format'

const props = defineProps<{ bookId: string; chapters: ChapterSummary[]; current?: number; compact?: boolean }>()
const emit = defineEmits<{ open: [n: number] }>()
const asked = ref(new Set<number>())

function ring(c: ChapterSummary) {
  const s = chapterState(c)
  const color = s === 'done' ? 'var(--ok)' : s === 'voicing' ? 'var(--accent)' : 'var(--pending)'
  const p = s === 'done' ? 100 : percent(c.segments_ready, c.segments)
  return { background: `conic-gradient(${color} ${p}%, var(--line) 0)` }
}

function label(c: ChapterSummary): string {
  const s = chapterState(c)
  if (s === 'text') return 'готовится текст'
  if (s === 'done') return c.duration_ms ? clock(c.duration_ms) : 'готова'
  if (s === 'voicing') return `озвучивается · ${percent(c.segments_ready, c.segments)}%`
  return 'в очереди'
}

async function sooner(c: ChapterSummary) {
  asked.value.add(c.position)
  try {
    const ch = await api.chapter(props.bookId, c.position)
    const first = ch.segments.find((s) => !s.audio && !s.failed)
    if (first) await api.want(props.bookId, first.id)
  } catch {
    asked.value.delete(c.position)
  }
}
</script>

<template>
  <ol class="chapters" :class="{ compact }">
    <li v-for="c in chapters" :key="c.position" :class="{ cur: c.position === current }">
      <button class="row" :aria-current="c.position === current ? 'true' : undefined" @click="emit('open', c.position)">
        <span class="n">{{ c.position + 1 }}</span>
        <span class="body">
          <span class="t">{{ c.title }}</span>
          <span v-if="!compact" class="small muted">
            {{ label(c) }}<template v-if="c.segments_failed"> · {{ c.segments_failed }} {{ plural(c.segments_failed, ['предложение пропущено', 'предложения пропущены', 'предложений пропущено']) }}</template>
          </span>
        </span>
        <span class="ring" :style="ring(c)" aria-hidden="true" />
        <span class="sr-only">{{ label(c) }}</span>
      </button>
      <button v-if="!compact && chapterState(c) === 'queued' && c.position !== current" class="sooner small"
              :disabled="asked.has(c.position)" @click="sooner(c)">
        {{ asked.has(c.position) ? 'озвучим раньше' : 'озвучить раньше' }}
      </button>
    </li>
  </ol>
</template>

<style scoped>
.chapters { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 2px; }
li { display: flex; align-items: center; gap: 4px; border-radius: 10px; }
li.cur { background: var(--line); }
.row { flex: 1; min-width: 0; display: flex; align-items: center; gap: 10px; min-height: 52px; padding: 6px 10px; border: 0; background: none; text-align: left; cursor: pointer; border-radius: 10px; }
.compact .row { min-height: 40px; }
.row:hover { background: var(--chip); }
.cur .t { font-weight: 600; }
.n { width: 22px; font-size: 13px; color: var(--muted); font-variant-numeric: tabular-nums; flex: none; }
.body { flex: 1; min-width: 0; display: flex; flex-direction: column; }
.t { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.ring { width: 16px; height: 16px; border-radius: 8px; flex: none; }
.sooner { border: 1px solid var(--border); background: var(--surface); border-radius: 16px; min-height: 32px; padding: 0 10px; cursor: pointer; color: var(--accent); flex: none; }
.sooner:disabled { color: var(--muted); cursor: default; }
</style>
