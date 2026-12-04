<script setup lang="ts">
interface Row {
  rank: number
  username: string
  game_id: string
  points: number
  effort: number
  games: number
}
interface Board {
  rule: string
  columns: Record<string, string>
  top: Row[]
  you: Row | null
}

const props = defineProps<{ game: GameKey; refreshKey?: unknown }>()
const board = ref<Board>()
const error = ref('')

async function load() {
  try {
    board.value = await api<Board>(`leaderboard/${props.game}`)
    error.value = ''
  } catch (problem: any) {
    error.value = problem.message
  }
}

onMounted(load)
watch(() => [props.game, props.refreshKey], load)

const youOutsideTop = computed(() => board.value?.you && !board.value.top.some(row => row.game_id === board.value?.you?.game_id))
</script>

<template>
  <section class="board" aria-live="polite">
    <p v-if="error" class="notice error">{{ error }}</p>
    <template v-else-if="board">
      <p class="rule">{{ board.rule }}</p>
      <p v-if="!board.top.length">No finished games yet. Finish one to take the top spot.</p>
      <table v-else>
        <thead>
          <tr>
            <th scope="col">Rank</th>
            <th scope="col">Player</th>
            <th scope="col">Game ID</th>
            <th v-for="(label, key) in board.columns" :key="key" scope="col">{{ label }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in board.top" :key="row.game_id" :class="{ me: row.game_id === board.you?.game_id }">
            <td>{{ row.rank }}</td>
            <td>{{ row.username }}</td>
            <td>{{ row.game_id }}</td>
            <td v-for="(label, key) in board.columns" :key="key">{{ row[key as keyof Row] }}</td>
          </tr>
        </tbody>
      </table>
      <p v-if="youOutsideTop && board.you" class="you">
        Your rank is {{ board.you.rank }}. <span v-for="(label, key) in board.columns" :key="key">{{ label }}: {{ board.you[key as keyof Row] }}. </span>
      </p>
      <p v-else-if="!board.you" class="you">Finish a game to join this board.</p>
    </template>
  </section>
</template>

<style scoped>
.rule { color: var(--muted); }
tr.me td { color: var(--marquee); font-weight: 800; }
td:first-child { font-family: var(--display); }
.you { margin-top: .75rem; color: var(--muted); }
</style>
