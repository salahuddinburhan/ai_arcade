<script setup lang="ts">
// A speech bubble pointing down at the control it is about. Place it inside an element
// with position: relative; it sits just above that element.
defineEmits<{ close: [] }>()
</script>

<template>
  <div class="bubble" role="status">
    <span><slot /></span>
    <button type="button" class="close" aria-label="Dismiss hint" @click="$emit('close')">×</button>
  </div>
</template>

<style scoped>
.bubble {
  position: absolute;
  bottom: calc(100% + .9em);
  left: 50%;
  z-index: 5;
  translate: -50% 0;
  width: max-content;
  max-width: 18em;
  padding: .7em 2.4em .7em 1em;
  border: .15em solid var(--bubble-edge, #e6b45a);
  border-radius: .9em;
  background: var(--bubble-bg, #fff4dc);
  color: var(--bubble-ink, #3b2414);
  font-weight: 700;
  line-height: 1.25;
  text-align: center;
  box-shadow: 0 0 0 .3em color-mix(in srgb, var(--bubble-edge, #e6b45a) 35%, transparent), 0 .5em 1.2em #0007;
  animation: pop .25s ease-out;
}
.bubble::after {
  content: '';
  position: absolute;
  top: 100%;
  left: 50%;
  translate: -50% 0;
  border: .7em solid transparent;
  border-top-color: var(--bubble-edge, #e6b45a);
}
.close {
  position: absolute;
  top: 50%;
  right: .45em;
  translate: 0 -50%;
  display: grid;
  place-items: center;
  width: 1.5em;
  height: 1.5em;
  padding: 0;
  border: 0;
  border-radius: 50%;
  background: var(--bubble-ink, #3b2414);
  color: var(--bubble-bg, #fff4dc);
  font-size: .95em;
  line-height: 1;
  cursor: pointer;
}
@keyframes pop { from { opacity: 0; translate: -50% .4em; } }
</style>
