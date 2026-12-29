<script setup lang="ts">
// Player with text (canvas: Main, DesktopPlayer). The current sentence is highlighted and kept in view; a
// click on a sentence jumps there (and asks for it first if it has no audio yet). Keys: space = play/pause
// (anywhere but a text field),
// ← → = previous / next sentence (NFR-8). Phone and tablet: chapters in a sheet; desktop: in a sidebar.
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, ApiError, type Segment, type Voice } from '../api'
import ChapterList from '../components/ChapterList.vue'
import ChapterText from '../components/ChapterText.vue'
import Icon from '../components/Icon.vue'
import Sheet from '../components/Sheet.vue'
import SleepSheet from '../components/SleepSheet.vue'
import VoiceSheet from '../components/VoiceSheet.vue'
import { clock, EMOTION, percent } from '../format'
import { Player } from '../player/engine'

const props = defineProps<{ id: string }>()
const route = useRoute()
const router = useRouter()
const player = new Player(props.id)
const s = player.state
const voices = ref<Voice[]>([])
const sheet = ref<'chapters' | 'sleep' | 'voice' | null>(null)
const loadError = ref<string | null>(null)
const textEl = ref<HTMLElement>()
let userScrolledAt = 0

const segs = computed(() => s.chapter?.segments ?? [])
const cur = computed<Segment | null>(() => segs.value[s.index] ?? null)
const chapterTitle = computed(() => (s.book && s.chapter ? s.book.chapters[s.chapter.position]?.title : '') ?? '')
const t = computed(() => player.timeline())
const bookPct = computed(() => (s.book ? percent(s.book.progress.segments_ready, s.book.progress.segments) : 0))
const missing = computed(() => segs.value.some((x) => !x.audio && !x.failed))
const failedHere = computed(() => segs.value.filter((x) => x.failed).length)

const voiceName = (id: number | null | undefined) => voices.value.find((v) => v.id === id)?.name ?? '…'
const voiceLabel = computed(() => {
  const v = s.book?.voices
  if (!v) return ''
  return cur.value?.is_dialogue && v.dialogue ? `Диалог — ${voiceName(v.dialogue)}` : `Рассказчик — ${voiceName(v.narrator)}`
})

const sleepLeft = computed(() => (s.sleep.kind === 'time' ? clock(s.sleep.endsAt - s.now) : s.sleep.kind === 'chapter' ? 'глава' : null))

onMounted(async () => {
  try {
    const ch = route.query.ch === undefined ? undefined : Number(route.query.ch)
    await player.open(ch)
    if (!s.book?.voices) return void router.replace(`/books/${props.id}/setup`)
    voices.value = await api.voices(s.book.language)
    await nextTick()
    scrollToCurrent(true)
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) return void router.replace('/')
    loadError.value = 'Не удалось открыть книгу. Сервер не отвечает?'
  }
  window.addEventListener('keydown', onKey)
  window.addEventListener('wheel', onUserScroll, { passive: true })
  window.addEventListener('touchmove', onUserScroll, { passive: true })
})

onBeforeUnmount(() => {
  player.dispose()
  window.removeEventListener('keydown', onKey)
  window.removeEventListener('wheel', onUserScroll)
  window.removeEventListener('touchmove', onUserScroll)
})

// keep the sentence being read in view, unless the user is scrolling the text himself right now
function onUserScroll() {
  userScrolledAt = Date.now()
}
function scrollToCurrent(force = false) {
  const el = textEl.value?.querySelector<HTMLElement>('.s.cur')
  if (!el || (!force && Date.now() - userScrolledAt < 4000)) return
  const r = el.getBoundingClientRect()
  const panel = document.querySelector('.panel')?.getBoundingClientRect().height ?? 200
  if (force || r.top < 80 || r.bottom > window.innerHeight - panel - 20) {
    el.scrollIntoView({ block: 'center', behavior: force ? 'auto' : 'smooth' })
  }
}
watch(() => [s.index, s.chapter?.position], () => void nextTick(() => scrollToCurrent()))
watch(() => [s.book?.title, chapterTitle.value], () => {
  if (s.book) player.setMetadata(s.book.title, chapterTitle.value)
})

function onKey(e: KeyboardEvent) {
  if (sheet.value || document.querySelector('dialog[open]')) return
  const tag = (e.target as HTMLElement).tagName
  if (['INPUT', 'TEXTAREA', 'SELECT'].includes(tag)) return
  // space always means play/pause, also when a control has focus after a click (Enter still presses it)
  if (e.key === ' ') {
    e.preventDefault()
    player.toggle()
  } else if (e.key === 'ArrowRight') {
    e.preventDefault()
    void player.next()
  } else if (e.key === 'ArrowLeft') {
    e.preventDefault()
    void player.prev()
  }
}

function onBar(e: MouseEvent) {
  const r = (e.currentTarget as HTMLElement).getBoundingClientRect()
  player.seek(((e.clientX - r.left) / r.width) * t.value.total)
}
function onBarKey(e: KeyboardEvent) {
  const step = 10000
  if (e.key === 'ArrowRight' || e.key === 'ArrowUp') player.seek(t.value.elapsed + step)
  else if (e.key === 'ArrowLeft' || e.key === 'ArrowDown') player.seek(Math.max(0, t.value.elapsed - step))
  else return
  e.preventDefault()
  e.stopPropagation()
}

async function openChapter(n: number) {
  sheet.value = null
  await player.openChapter(n)
  await nextTick()
  scrollToCurrent(true)
}

async function voiceChanged() {
  sheet.value = null
  await player.reload()
}

const rateLabel = computed(() => `${String(s.rate).replace('.', ',')}×`)
</script>

<template>
  <div class="player-page">
    <header class="ph">
      <RouterLink to="/" class="back" aria-label="К библиотеке"><Icon name="back" /><span class="wide-only">Мои книги</span></RouterLink>
      <div class="title">
        <div class="bt">{{ s.book?.title }}<span class="wide-only muted"> · озвучено {{ bookPct }}%</span></div>
        <div class="ct small muted">Глава {{ (s.chapter?.position ?? 0) + 1 }} · {{ chapterTitle }}</div>
      </div>
      <button class="btn wide-only" @click="sheet = 'voice'">Сменить голос</button>
      <button class="icon-btn no-side" aria-label="Список глав" @click="sheet = 'chapters'"><Icon name="list" /></button>
    </header>

    <div v-if="loadError" class="page"><div class="error-box" role="alert">{{ loadError }}</div></div>

    <div class="layout">
      <nav v-if="s.book" class="side" aria-label="Главы">
        <div class="small muted side-h">Главы</div>
        <ChapterList :book-id="props.id" :chapters="s.book.chapters" :current="s.chapter?.position" compact @open="openChapter" />
      </nav>

      <main ref="textEl" class="text">
        <article v-if="s.chapter">
          <div class="small muted wide-only">Глава {{ s.chapter.position + 1 }}</div>
          <ChapterText :segs="segs" :index="s.index" :waiting="s.waiting" @pick="(i) => player.jump(i)" />
          <p v-if="missing" class="notice"><Icon name="clock" :size="16" /> Часть текста ещё озвучивается. Нажмите на предложение, чтобы озвучить его первым.</p>
          <p v-if="failedHere" class="notice"><Icon name="alert" :size="16" /> {{ failedHere }} — не удалось озвучить, плеер их пропускает (зачёркнуты).</p>
          <div v-if="!s.chapter.text_ready" class="notice"><Icon name="clock" :size="16" /> Текст главы ещё готовится…</div>
        </article>
      </main>
    </div>

    <section class="panel" aria-label="Плеер">
      <div class="inner">
        <div class="row1 small">
          <button class="voice" @click="sheet = 'voice'">
            <span class="vn">{{ voiceLabel }}</span><span class="muted"> · синтезированный голос</span>
          </button>
          <span v-if="s.waiting" class="chip wait" aria-live="polite">готовится…</span>
          <span v-else-if="cur?.emotion" class="chip">эмоция: {{ EMOTION[cur.emotion] }}</span>
        </div>

        <div class="bar-wrap">
          <div class="track" role="slider" tabindex="0" aria-label="Позиция в главе" :aria-valuemin="0"
               :aria-valuemax="Math.round(t.total / 1000)" :aria-valuenow="Math.round(t.elapsed / 1000)"
               :aria-valuetext="`${clock(t.elapsed)} из ${clock(t.total)}`" @click="onBar" @keydown="onBarKey">
            <i class="ready" :style="{ width: (t.total ? (100 * t.ready) / t.total : 0) + '%' }" />
            <i class="played" :style="{ width: (t.total ? (100 * t.elapsed) / t.total : 0) + '%' }" />
          </div>
          <div class="times small muted">
            <span>{{ clock(t.elapsed) }}</span>
            <span v-if="t.ready < t.total">готово до {{ clock(t.ready) }}</span>
            <span>{{ missing ? '≈ ' : '' }}{{ clock(t.total) }}</span>
          </div>
        </div>

        <div class="controls">
          <button class="pill rate" aria-label="Скорость воспроизведения" @click="player.cycleRate()">{{ rateLabel }}</button>
          <div class="mid">
            <button class="icon-btn big" aria-label="Предыдущее предложение" @click="player.prev()"><Icon name="prev" :size="26" /></button>
            <button class="playbtn" :aria-label="s.playing ? 'Пауза' : 'Слушать'" @click="player.toggle()">
              <Icon :name="s.playing ? 'pause' : 'play'" fill :size="28" />
            </button>
            <button class="icon-btn big" aria-label="Следующее предложение" @click="player.next()"><Icon name="next" :size="26" /></button>
          </div>
          <button class="pill sleep" :class="{ on: sleepLeft }" :aria-label="sleepLeft ? `Таймер сна: ${sleepLeft}` : 'Таймер сна'" @click="sheet = 'sleep'">
            <Icon name="moon" :size="18" /><span v-if="sleepLeft" class="small">{{ sleepLeft }}</span><span v-else class="wide-only small">Таймер сна</span>
          </button>
        </div>
        <div v-if="s.error" class="error-box small" role="alert">{{ s.error }}</div>
        <div class="keys small muted wide-only">Клавиши: пробел — пауза, ← → — предложение назад и вперёд</div>
      </div>
    </section>

    <Sheet v-if="sheet === 'chapters' && s.book" title="Главы" @close="sheet = null">
      <ChapterList :book-id="props.id" :chapters="s.book.chapters" :current="s.chapter?.position" @open="openChapter" />
    </Sheet>
    <SleepSheet v-if="sheet === 'sleep'" :sleep="s.sleep" :now="s.now" @set="(x) => player.setSleep(x)" @close="sheet = null" />
    <VoiceSheet v-if="sheet === 'voice' && s.book" :book="s.book" :voices="voices" :from-segment="cur?.id ?? null"
                @done="voiceChanged" @close="sheet = null" />
  </div>
</template>

<style scoped>
.player-page { min-height: 100vh; display: flex; flex-direction: column; }
.ph { position: sticky; top: 0; z-index: 2; background: var(--bg); display: flex; align-items: center; gap: 8px; padding: 10px 12px 8px 8px; }
.back { display: flex; align-items: center; gap: 6px; height: 44px; min-width: 44px; justify-content: center; border-radius: 22px; color: var(--ink-2); }
.title { flex: 1; min-width: 0; text-align: center; }
.bt { font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.ct { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.layout { flex: 1; display: flex; align-items: flex-start; }
.side { display: none; }
.text { flex: 1; min-width: 0; padding: 4px 24px 32px; }
article { max-width: 680px; margin: 0 auto; }
.notice { margin: 8px 0 0; }

.panel { position: sticky; bottom: 0; z-index: 2; background: var(--surface); border-radius: 20px 20px 0 0; box-shadow: 0 -4px 24px rgba(31, 29, 26, .08); padding: 14px 20px calc(18px + env(safe-area-inset-bottom)); }
.inner { max-width: 1120px; margin: 0 auto; display: flex; flex-direction: column; gap: 12px; }
.row1 { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.voice { border: 0; background: none; padding: 0; min-height: 32px; text-align: left; cursor: pointer; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.vn { font-weight: 600; text-decoration: underline; text-decoration-color: var(--pending); text-underline-offset: 3px; }
.chip.wait { background: var(--mark); color: var(--accent); }
.track { position: relative; height: 6px; border-radius: 3px; background: var(--line); cursor: pointer; }
.track::before { content: ''; position: absolute; inset: -10px 0; } /* bigger hit area */
.track i { position: absolute; left: 0; top: 0; bottom: 0; border-radius: 3px; }
.track .ready { background: var(--accent-soft); }
.track .played { background: var(--accent); }
.times { display: flex; justify-content: space-between; margin-top: 6px; font-variant-numeric: tabular-nums; }
.controls { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.mid { display: flex; align-items: center; gap: 8px; }
.icon-btn.big { width: 48px; height: 48px; }
.playbtn { width: 68px; height: 68px; border: 0; border-radius: 34px; background: var(--accent); color: #fff; cursor: pointer; display: flex; align-items: center; justify-content: center; }
.pill { min-width: 52px; height: 44px; padding: 0 12px; border: 1px solid var(--border); background: var(--surface); border-radius: 22px; font-weight: 600; cursor: pointer; display: inline-flex; align-items: center; justify-content: center; gap: 6px; }
.pill.on { border-color: var(--accent); color: var(--accent); }
.keys { text-align: center; }
.wide-only { display: none; }

@media (min-width: 700px) {
  .text { padding: 16px 40px 40px; }
  .wide-only { display: inline; }
  .btn.wide-only, .keys.wide-only { display: flex; }
  .keys.wide-only { justify-content: center; }
  .title { text-align: left; }
  .ph { padding: 12px 24px; border-bottom: 1px solid var(--line); }
  .back { padding: 0 12px 0 6px; }
  .panel { border-radius: 0; border-top: 1px solid var(--line); padding: 12px 24px 16px; }
}
@media (min-width: 1100px) {
  .no-side { display: none; }
  .side { display: block; position: sticky; top: 69px; width: 280px; flex: none; max-height: calc(100vh - 69px - 170px); overflow-y: auto; padding: 20px 12px 20px 20px; }
  .side-h { font-weight: 600; padding: 0 10px 8px; }
  .text { padding: 28px 32px 40px; }
}
</style>
