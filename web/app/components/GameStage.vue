<script setup lang="ts">
// A game screen drawn over one of the illustrated scenes in design/game-states.
// On a wide screen the stage keeps the art's 16:9 shape and every StageLayer sits at a fixed
// place on it, so the controls cover the panels painted into the art. Below 700px the scene
// shrinks to a cropped strip (crop, in % of the art) and the layers stack underneath it.
const props = defineProps<{
  scene: string
  label: string
  crop: { x: number; y: number; w: number; h: number }
}>()

const ART_W = 1672
const ART_H = 941
const cropVars = computed(() => ({
  '--cx': props.crop.x,
  '--cy': props.crop.y,
  '--cw': props.crop.w,
  '--ch': props.crop.h,
  '--crop-aspect': `${(props.crop.w * ART_W) / (props.crop.h * ART_H)}`,
}))
</script>

<template>
  <div class="stage-wrap">
    <section class="stage" :aria-label="label" :style="cropVars">
      <div class="backdrop">
        <Transition name="scene">
          <img :key="scene" :src="scene" alt="" decoding="async">
        </Transition>
      </div>
      <slot />
    </section>
  </div>
</template>

<style scoped>
.stage-wrap { container: stage / inline-size; }
.stage {
  position: relative;
  aspect-ratio: 1672 / 941;
  overflow: hidden;
  border-radius: 18px;
  font-size: 1.42cqw;
  line-height: 1.3;
  box-shadow: 0 18px 40px #0008;
  isolation: isolate;
}
.backdrop { position: absolute; inset: 0; z-index: -1; overflow: hidden; }
.backdrop img { position: absolute; inset: 0; width: 100%; height: 100%; display: block; }
.scene-enter-active { transition: opacity .35s ease; }
.scene-leave-active { transition: opacity .35s ease; }
.scene-enter-from, .scene-leave-to { opacity: 0; }

@container stage (max-width: 700px) {
  .stage {
    aspect-ratio: auto;
    display: flex;
    flex-direction: column;
    gap: .75rem;
    padding: 0 0 .75rem;
    font-size: 15px;
    background: var(--stage-ground, #1d1a2a);
  }
  .backdrop {
    position: relative;
    inset: auto;
    z-index: 0;
    aspect-ratio: var(--crop-aspect);
  }
  .backdrop img {
    inset: auto;
    width: calc(100% * 100 / var(--cw));
    height: calc(100% * 100 / var(--ch));
    left: calc(-100% * var(--cx) / var(--cw));
    top: calc(-100% * var(--cy) / var(--ch));
    max-width: none;
  }
}
</style>
