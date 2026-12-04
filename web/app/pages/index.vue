<script setup lang="ts">
interface Board {
  you: { rank: number } | null
  top: unknown[]
}

const player = usePlayer()
const ranks = ref<Record<string, string>>({})

onMounted(async () => {
  for (const game of GAMES) {
    try {
      const board = await api<Board>(`leaderboard/${game.key}`)
      ranks.value[game.key] = board.you ? `Your rank: ${board.you.rank}` : 'Not on the board yet'
    } catch {
      ranks.value[game.key] = ''
    }
  }
})
</script>

<template>
  <div class="page">
    <h1 class="welcome">Pick a game, {{ player?.username }}</h1>
    <ul class="shelf">
      <li v-for="game in GAMES" :key="game.key" class="cartridge" :style="{ '--tone': game.color }">
        <NuxtLink :to="`/games/${game.key}`" class="cover" :aria-label="`Play ${game.name}`">
          <GameArt :game="game.key" />
          <span class="genre">{{ game.genre }}</span>
        </NuxtLink>
        <div class="label">
          <h2>{{ game.name }}</h2>
          <p>{{ game.pitch }}</p>
          <p class="cast">{{ game.cast }}</p>
          <div class="actions">
            <NuxtLink :to="`/games/${game.key}`" class="button">Play</NuxtLink>
            <NuxtLink :to="`/games/${game.key}/leaderboard`">Leaderboard</NuxtLink>
          </div>
          <p class="rank">{{ ranks[game.key] }}</p>
        </div>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.welcome { margin-bottom: 1.5rem; }
.shelf {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(20rem, 100%), 1fr));
  gap: 2rem;
}
.cartridge {
  display: flex;
  flex-direction: column;
  border-radius: var(--radius) var(--radius) 6px 6px;
  background: var(--tone);
  box-shadow: 8px 8px 0 #0b0d2a;
  clip-path: polygon(0 0, calc(100% - 28px) 0, 100% 28px, 100% 100%, 0 100%);
}
.cover { position: relative; display: block; aspect-ratio: 16 / 9; margin: 10px 10px 0; border-radius: 8px; overflow: hidden; }
.cover:hover :deep(svg) { transform: scale(1.04); }
.cover :deep(svg) { transition: transform .25s ease; }
.genre {
  position: absolute;
  left: .6rem;
  bottom: .6rem;
  padding: .15em .6em;
  border-radius: 999px;
  background: #000a;
  color: #fff;
  font-size: .85rem;
  font-weight: 700;
}
.label { flex: 1; display: flex; flex-direction: column; margin: 10px; padding: 1rem 1.1rem; border-radius: 8px; background: var(--panel); }
.label h2 { font: 400 1.35rem/1.15 var(--display); color: var(--ink); }
.cast { color: var(--muted); font-size: .95rem; }
.actions { display: flex; align-items: center; gap: 1.25rem; margin-top: auto; }
.rank { margin: .75rem 0 0; min-height: 1.5em; color: var(--muted); font-size: .9rem; }
</style>
