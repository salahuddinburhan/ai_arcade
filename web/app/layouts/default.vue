<script setup lang="ts">
const player = usePlayer()
const route = useRoute()
const onGame = computed(() => route.path.startsWith('/games/'))
</script>

<template>
  <div class="shell">
    <header class="bar">
      <NuxtLink to="/" class="logo" aria-label="AI Arcade, all games">AI Arcade</NuxtLink>
      <nav aria-label="Main">
        <NuxtLink to="/" :class="{ here: route.path === '/' }">Games</NuxtLink>
        <NuxtLink to="/games/mystery/leaderboard" :class="{ here: route.path.endsWith('/leaderboard') }">Leaderboards</NuxtLink>
        <NuxtLink to="/account" :class="{ here: route.path === '/account' }">Account</NuxtLink>
      </nav>
      <div v-if="player" class="who">
        <span>{{ player.username }} <small>{{ player.game_id }}</small></span>
        <button class="button quiet" type="button" @click="signOut()">Sign out</button>
      </div>
    </header>
    <NuxtLink v-if="onGame" to="/" class="back">Back to games</NuxtLink>
    <main>
      <slot />
    </main>
  </div>
</template>

<style scoped>
.bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: .75rem 2rem;
  padding: .75rem max(1rem, (100% - 72rem) / 2);
  background: var(--panel-deep);
  border-bottom: 3px solid var(--marquee);
}
.logo {
  font: 400 1.5rem/1 var(--display);
  color: var(--marquee);
  text-decoration: none;
  text-shadow: 3px 3px 0 #000a;
}
nav { display: flex; gap: 1.25rem; }
nav a { color: var(--ink); font-weight: 700; text-decoration: none; padding: .25rem 0; border-bottom: 3px solid transparent; }
nav a:hover, nav a.here { border-bottom-color: var(--marquee); color: var(--ink); }
.who { display: flex; align-items: center; gap: .75rem; margin-left: auto; font-weight: 700; }
.who small { color: var(--muted); font-weight: 600; }
.who .button { padding: .35em .8em; }
.back {
  display: block;
  width: min(72rem, 100% - 2rem);
  margin: 1rem auto 0;
  font-weight: 700;
}
</style>
