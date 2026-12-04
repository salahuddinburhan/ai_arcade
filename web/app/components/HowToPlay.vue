<script setup lang="ts">
// The "How to play" button and its dialog. "Practice tutorial" starts a rehearsal that the
// page runs on its own: it never calls the server and never touches the real game.
defineProps<{ title: string; steps: string[]; practice?: boolean }>()
const emit = defineEmits<{ practice: [] }>()
const dialog = ref<HTMLDialogElement>()

function open() {
  dialog.value?.showModal()
}
function rehearse() {
  dialog.value?.close()
  emit('practice')
}
defineExpose({ open })
</script>

<template>
  <button type="button" class="how" @click="open">
    <span class="mark" aria-hidden="true">?</span> How to play
  </button>
  <dialog ref="dialog" class="how-dialog" aria-labelledby="how-title">
    <h2 id="how-title">{{ title }}</h2>
    <ol>
      <li v-for="step in steps" :key="step">{{ step }}</li>
    </ol>
    <div class="how-actions">
      <button v-if="practice" type="button" class="primary" @click="rehearse">Practice tutorial</button>
      <button type="button" @click="dialog?.close()">Return to game</button>
    </div>
  </dialog>
</template>

<style scoped>
.how {
  display: inline-flex;
  align-items: center;
  gap: .45em;
  width: 100%;
  height: 100%;
  justify-content: center;
  padding: .3em .9em;
  border: .16em solid var(--how-edge, #c99a62);
  border-radius: 999px;
  background: var(--how-bg, #fbe6c6);
  color: var(--how-ink, #2b2141);
  font: 700 1.15em/1 var(--how-font, inherit);
  white-space: nowrap;
  cursor: pointer;
  box-shadow: 0 .2em .5em #0006;
}
.how:hover { filter: brightness(1.06); }
.mark {
  display: grid;
  place-items: center;
  width: 1.35em;
  height: 1.35em;
  border-radius: 50%;
  background: var(--how-ink, #2b2141);
  color: var(--how-bg, #fbe6c6);
  font-size: .9em;
}
.how-dialog {
  width: min(30rem, 92vw);
  padding: 1.5rem 1.75rem;
  border: 3px solid var(--how-edge, #c99a62);
  border-radius: 18px;
  background: var(--how-bg, #fbe6c6);
  color: var(--how-ink, #2b2141);
  font: 400 1rem/1.5 var(--how-font, inherit);
}
.how-dialog::backdrop { background: #000a; }
.how-dialog h2 { font-size: 1.5rem; }
.how-dialog ol { padding-left: 1.25rem; margin: 0 0 1.25rem; }
.how-dialog li { margin-bottom: .4rem; }
.how-actions { display: flex; flex-wrap: wrap; gap: .6rem; }
.how-actions button {
  padding: .55em 1.1em;
  border: 2px solid var(--how-edge, #c99a62);
  border-radius: 999px;
  background: transparent;
  color: inherit;
  font-weight: 700;
  cursor: pointer;
}
.how-actions .primary { background: var(--how-action, #2b2765); border-color: var(--how-action, #2b2765); color: #fff; }

@container stage (max-width: 700px) {
  .how { width: auto; height: auto; font-size: .95rem; }
}
</style>
