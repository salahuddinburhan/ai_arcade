<script setup lang="ts">
const props = defineProps<{ game: GameKey }>()
const info = computed(() => gameInfo(props.game)!)
</script>

<template>
  <header class="game-head" :style="{ '--tone': info.color }">
    <div class="art"><GameArt :game="game" /></div>
    <div>
      <h1>{{ info.name }}</h1>
      <p>{{ info.rules }}</p>
    </div>
  </header>
</template>

<style scoped>
.game-head { display: grid; grid-template-columns: 12rem 1fr; gap: 1.5rem; align-items: center; margin-bottom: 1.5rem; }
.art { aspect-ratio: 16 / 9; border-radius: 10px; overflow: hidden; border: 4px solid var(--tone); }
h1 { color: var(--ink); text-shadow: 3px 3px 0 var(--tone); }
p { color: var(--muted); }
@media (max-width: 600px) {
  .game-head { grid-template-columns: 1fr; }
  .art { width: 10rem; }
}
</style>
