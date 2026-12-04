<script setup lang="ts">
// One block of controls on a GameStage. box is [left, top, right, bottom] in % of the art.
// "wide" layers only make sense on top of the full scene and are dropped on narrow screens;
// "narrow" layers appear only there.
const props = defineProps<{ box: [number, number, number, number]; only?: 'wide' | 'narrow' }>()
const place = computed(() => {
  const [left, top, right, bottom] = props.box
  return { '--l': `${left}%`, '--t': `${top}%`, '--w': `${right - left}%`, '--h': `${bottom - top}%` }
})
</script>

<template>
  <div class="layer" :class="only && `only-${only}`" :style="place">
    <slot />
  </div>
</template>

<style scoped>
.layer {
  position: absolute;
  left: var(--l);
  top: var(--t);
  width: var(--w);
  height: var(--h);
}
/* !important: a page's own display rule on the layer must not bring it back. */
.only-narrow { display: none !important; }

@container stage (max-width: 700px) {
  .layer {
    position: relative;
    left: auto;
    top: auto;
    width: auto;
    height: auto;
    margin: 0 .75rem;
  }
  .only-wide { display: none !important; }
  .only-narrow { display: block !important; }
}
</style>
