<script setup lang="ts">
// A bottom sheet on the phone, a centred dialog from the tablet up. Native <dialog>: focus stays inside,
// Esc closes it, the page behind cannot be clicked (keyboard use, NFR-8).
import { onMounted, ref } from 'vue'
import Icon from './Icon.vue'

defineProps<{ title: string }>()
const emit = defineEmits<{ close: [] }>()
const el = ref<HTMLDialogElement>()

onMounted(() => el.value?.showModal())

function onClick(e: MouseEvent) {
  if (e.target === el.value) emit('close') // click on the backdrop
}
</script>

<template>
  <dialog ref="el" class="sheet" :aria-label="title" @close="emit('close')" @click="onClick">
    <div class="inner">
      <header>
        <h2>{{ title }}</h2>
        <button class="icon-btn" aria-label="Закрыть" @click="emit('close')"><Icon name="close" /></button>
      </header>
      <slot />
    </div>
  </dialog>
</template>

<style scoped>
.sheet {
  border: 0; padding: 0; margin: auto auto 0; width: 100%; max-width: 100%; max-height: 88vh;
  border-radius: 20px 20px 0 0; background: var(--surface); color: var(--ink);
}
.sheet::backdrop { background: rgba(31, 29, 26, .35); }
.inner { padding: 8px 20px 24px; overflow-y: auto; max-height: 88vh; }
header { display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 8px 0 8px; position: sticky; top: 0; background: var(--surface); }
h2 { font-family: var(--serif); font-size: 22px; font-weight: 600; }
@media (min-width: 700px) {
  .sheet { margin: auto; width: 520px; border-radius: 20px; }
}
</style>
