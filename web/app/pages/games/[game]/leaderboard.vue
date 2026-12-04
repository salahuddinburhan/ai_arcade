<script setup lang="ts">
definePageMeta({
  validate: route => GAMES.some(game => game.key === route.params.game),
})

const route = useRoute()
const info = computed(() => gameInfo(route.params.game as string)!)
useHead(() => ({ title: `${info.value.name} leaderboard` }))
</script>

<template>
  <div class="page">
    <h1>Leaderboards</h1>
    <nav class="tabs" aria-label="Choose a game">
      <NuxtLink
        v-for="game in GAMES"
        :key="game.key"
        :to="`/games/${game.key}/leaderboard`"
        :style="{ '--tone': game.color }"
        :aria-current="game.key === info.key ? 'page' : undefined"
      >{{ game.name }}</NuxtLink>
    </nav>
    <section class="panel" :style="{ borderColor: info.color }">
      <LeaderBoard :game="info.key" />
      <NuxtLink :to="`/games/${info.key}`" class="button">Play {{ info.name }}</NuxtLink>
    </section>
  </div>
</template>

<style scoped>
.tabs { display: flex; flex-wrap: wrap; gap: .5rem; margin-bottom: 1rem; }
.tabs a {
  padding: .45em 1em;
  border-radius: 10px 10px 0 0;
  background: var(--panel);
  color: var(--ink);
  font-weight: 800;
  text-decoration: none;
  border-bottom: 4px solid transparent;
}
.tabs a[aria-current="page"] { background: var(--tone); border-bottom-color: var(--marquee); }
.panel :deep(table) { margin-bottom: 1rem; }
.panel > .button { margin-top: 1rem; }
</style>
