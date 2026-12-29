<script setup lang="ts">
import { computed } from 'vue'
import type { Book } from '../api'
import { bookLink, bookMeta, bookState, bookStatus, percent } from '../format'
import Icon from './Icon.vue'

const props = defineProps<{ book: Book; tint: string }>()
const state = computed(() => bookState(props.book))
const color = computed(() => ({
  failed: 'var(--bad)', ready: 'var(--ok)', voicing: 'var(--accent)', queued: 'var(--muted)',
  reading: 'var(--muted)', choose: 'var(--accent)',
})[state.value])
const pct = computed(() => percent(props.book.progress.segments_ready, props.book.progress.segments))
</script>

<template>
  <RouterLink :to="bookLink(book)" class="book card">
    <div class="cover" :style="{ background: tint }"><Icon name="book" /></div>
    <div class="body">
      <div class="title">{{ book.title }}</div>
      <div class="small muted">{{ bookMeta(book) }}</div>
      <div class="status small" :style="{ color }">
        <span class="dot" :style="{ background: color }" />
        <span>{{ bookStatus(book) }}</span>
      </div>
      <div v-if="state === 'voicing'" class="bar" role="progressbar" :aria-valuenow="pct" aria-valuemin="0"
           aria-valuemax="100" aria-label="Озвучено"><i :style="{ width: pct + '%' }" /></div>
    </div>
  </RouterLink>
</template>

<style scoped>
.book { display: flex; gap: 14px; padding: 12px; }
.book:hover { box-shadow: 0 2px 12px rgba(31, 29, 26, .06); }
.cover { width: 56px; height: 76px; border-radius: 8px; flex: none; display: flex; align-items: center; justify-content: center; color: var(--ink-2); }
.body { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 3px; }
.title { font-size: 16px; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.status { display: flex; align-items: center; gap: 6px; margin-top: 2px; }
.bar { margin-top: 4px; }
</style>
