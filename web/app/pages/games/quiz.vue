<script setup lang="ts">
import '@fontsource-variable/fredoka'

// Quiz Showdown, drawn from design/game-states/quiz. The question board and your podium
// cover the ones painted into the studio; the opponents' scores sit on their podiums.
const { show, secondsLeft, busy, error, resume, start, chooseTopic, answer, startRound } = useQuiz()
onMounted(resume)

const SCENE = '/games/quiz/studio.jpg'
const CROP = { x: 55, y: 4, w: 45, h: 34 }
const LETTERS = 'ABCD'
const RIVALS: Contestant[] = ['rookie', 'professor', 'joker']
const TOPICS = ['Science', 'Geography', 'History', 'Food']
const CHIPS: Record<string, [number, number, number, number]> = {
  rookie: [59, 39, 69.6, 47],
  professor: [70.2, 39, 80.6, 47],
  joker: [83, 39, 94, 47],
}

const topic = ref('')
const picked = ref<number | null>(null)
const seen = ref(0)
const reviewing = ref<number | null>(null)
const practice = ref<'ask' | 'retry' | 'done' | null>(null)

// Rounds closed since the player last looked are revealed one at a time.
watch(() => show.value?.id, () => { seen.value = show.value?.history.length ?? 0 }, { immediate: true })
watch(() => show.value?.current?.number, () => { picked.value = null })
const reveal = computed(() => show.value?.history[seen.value])

const screen = computed(() => {
  if (practice.value) return 'practice'
  if (!show.value) return 'lobby'
  if (reviewing.value !== null) return 'review'
  if (show.value.status === 'choosing_topic') return 'topic'
  if (reveal.value) return reveal.value.skipped ? 'skipped' : 'reveal'
  if (show.value.status === 'finished') return 'final'
  if (show.value.current?.waiting) return 'ready'
  return 'question'
})

function acknowledge() {
  seen.value++
  if (!reveal.value && show.value?.current?.waiting) startRound()
}
async function newShow() {
  reviewing.value = null
  topic.value = ''
  await start()
}
function pick(index: number) {
  if (picked.value !== null || busy.value) return
  picked.value = index
  answer(index)
}

const scores = computed(() => show.value?.scores ?? { you: 0, rookie: 0, professor: 0, joker: 0 })
const roundNumber = computed(() => {
  if (screen.value === 'review') return show.value!.history[reviewing.value!]!.number
  if (reveal.value) return reveal.value.number
  return show.value?.current?.number ?? show.value?.rounds_total ?? 5
})
const total = computed(() => show.value?.rounds_total ?? 5)
const dotState = (index: number) => {
  const number = index + 1
  if (number < roundNumber.value) return 'done'
  if (number === roundNumber.value) return 'now'
  return ''
}

// What happened in the round being revealed or reviewed.
const shown = computed(() => screen.value === 'review' ? show.value!.history[reviewing.value!] : reveal.value)
const outcome = computed(() => {
  const round = shown.value
  if (!round || round.skipped) return null
  const mine = round.picks?.you ?? null
  const right = round.correct!
  if (round.late) return { kind: 'late', title: 'Time’s up.', note: 'No answer · +0 points' }
  if (mine === null) return { kind: 'late', title: 'You passed.', note: 'No answer · +0 points' }
  if (mine === right) return { kind: 'right', title: 'Correct!', note: `+${round.points?.you ?? 10} points` }
  return { kind: 'wrong', title: 'Incorrect.', note: '+0 points' }
})
const optionMark = (index: number) => {
  const round = shown.value
  if (!round || round.skipped) return ''
  if (index === round.correct) return 'right'
  if (index === round.picks?.you) return 'wrong'
  return ''
}
const rivalPick = (player: Contestant) => {
  const round = reveal.value
  if (!round || round.skipped) return ''
  const choice = round.picks?.[player]
  if (choice === null || choice === undefined) return '–'
  return `${LETTERS[choice]}${choice === round.correct ? ' ✓' : ''}`
}

const standings = computed(() => (Object.keys(CONTESTANTS) as Contestant[])
  .map(player => ({ player, name: CONTESTANTS[player], score: scores.value[player] }))
  .sort((a, b) => b.score - a.score))
const finalTitle = computed(() => {
  const winners = show.value?.result?.winners ?? []
  if (winners.length > 1) return winners.includes('you') ? 'Joint winners!' : `${winners.map(player => CONTESTANTS[player]).join(' and ')} share the win`
  return winners[0] === 'you' ? 'You won the show!' : `${CONTESTANTS[winners[0]!]} wins`
})
const reviewRound = (step: number) => {
  const size = show.value!.history.length
  reviewing.value = ((reviewing.value ?? 0) + step + size) % size
}

// Hint while the clock runs down: "Tap one answer on your podium."
const hintClosed = ref(false)
const hintOn = computed(() => screen.value === 'question' && picked.value === null && secondsLeft.value <= 18 && secondsLeft.value > 0 && !hintClosed.value)
onMounted(() => { hintClosed.value = sessionStorage.getItem('hint-dismissed:quiz-answer') === '1' })
function closeHint() {
  hintClosed.value = true
  sessionStorage.setItem('hint-dismissed:quiz-answer', '1')
}

const PRACTICE = { question: 'Which shape has three sides?', options: ['Triangle', 'Square', 'Circle', 'Hexagon'] }
const howTo = [
  'Choose a topic. The show has five rounds against Rookie, Professor and Joker.',
  'Each question has four answers. Tap one on your podium within 30 seconds; the server keeps the time.',
  'A correct answer earns 10 points. After each round you see the answer and everyone’s picks.',
  'The next question waits until you press Next round, so reading the reveal never costs you time.',
]
</script>

<template>
  <div class="page quiz">
    <h1 class="sr-only">Quiz Showdown</h1>

    <GameStage :scene="SCENE" :crop="CROP" label="Quiz Showdown">
      <StageLayer :box="[84.6, 2, 98.6, 9.4]" class="how-layer">
        <HowToPlay title="How to play Quiz Showdown" :steps="howTo" practice @practice="practice = 'ask'" />
      </StageLayer>

      <!-- Opponents' scores, on their podiums. -->
      <StageLayer v-for="player in RIVALS" :key="player" :box="CHIPS[player]!" only="wide" class="score-chip">
        <span class="sr-only">{{ CONTESTANTS[player] }}:</span> {{ scores[player] }}
        <small v-if="screen === 'reveal'" class="their-pick">{{ rivalPick(player) }}</small>
      </StageLayer>

      <!-- The question board. -->
      <StageLayer :box="[14, 6.5, 54.5, 47.5]" class="board" aria-live="polite">
        <template v-if="screen === 'practice'">
          <div class="board-bar"><span>Rehearsal · untimed</span></div>
          <p class="question">{{ PRACTICE.question }}</p>
          <p v-if="practice === 'retry'" class="banner wrong">A square has four sides. Try again.</p>
          <p v-if="practice === 'done'" class="banner right">Correct! +10 points</p>
        </template>
        <template v-else-if="screen === 'lobby'">
          <p class="board-kicker">Tonight on</p>
          <p class="question big">Quiz Showdown</p>
          <p class="board-note">Five rounds against Rookie, Professor and Joker.</p>
        </template>
        <template v-else-if="screen === 'topic'">
          <p class="question">Choose a topic</p>
          <p class="board-note">Five rounds against Rookie, Professor and Joker. Each correct answer earns 10 points.</p>
        </template>
        <template v-else-if="screen === 'final'">
          <p class="question">{{ finalTitle }}</p>
          <ol class="standings">
            <li v-for="row in standings" :key="row.player" :class="{ me: row.player === 'you' }">
              <span>{{ row.name }}</span><b>{{ row.score }}</b>
            </li>
          </ol>
        </template>
        <template v-else-if="screen === 'skipped'">
          <div class="board-bar">
            <span class="dots"><i v-for="n in total" :key="n" :class="dotState(n - 1)" /></span>
            <span>Round {{ roundNumber }} of {{ total }}</span>
          </div>
          <p class="question">📣 Round skipped.</p>
          <p class="board-note">The host could not prepare a usable question. No points awarded.</p>
        </template>
        <template v-else-if="screen === 'ready'">
          <div class="board-bar">
            <span class="dots"><i v-for="n in total" :key="n" :class="dotState(n - 1)" /></span>
            <span>Round {{ roundNumber }} of {{ total }}</span>
            <span class="clock">30s</span>
          </div>
          <p class="question">Ready for round {{ roundNumber }}?</p>
          <p class="board-note">The clock starts when you do.</p>
        </template>
        <template v-else-if="screen === 'review'">
          <p class="board-kicker">Round review</p>
          <div class="board-bar">
            <span class="dots"><i v-for="n in total" :key="n" :class="dotState(n - 1)" /></span>
            <span>Round {{ roundNumber }} of {{ total }}</span>
          </div>
          <template v-if="shown?.skipped">
            <p class="question">This round was skipped.</p>
          </template>
          <template v-else>
            <p class="question small">{{ shown!.question }}</p>
            <div class="review-row">
              <p class="box"><small>Your pick</small>{{ shown!.picks?.you == null ? 'No answer' : shown!.options![shown!.picks!.you] }}</p>
              <p class="box gold"><small>Correct answer</small>{{ shown!.options![shown!.correct!] }}</p>
              <p class="box points">+{{ shown!.points?.you ?? 0 }}</p>
            </div>
          </template>
        </template>
        <template v-else>
          <div class="board-bar">
            <span class="dots"><i v-for="n in total" :key="n" :class="dotState(n - 1)" /></span>
            <span>Round {{ roundNumber }} of {{ total }}</span>
            <span class="clock" :class="{ low: screen === 'question' && secondsLeft <= 5 }" role="timer">
              {{ screen === 'question' ? secondsLeft : 0 }}s
            </span>
          </div>
          <p class="question">{{ screen === 'reveal' ? shown!.question : show!.current!.question }}</p>
          <template v-if="screen === 'reveal' && outcome">
            <p class="banner" :class="outcome.kind">{{ outcome.kind === 'late' ? '⏰ ' : '' }}{{ outcome.title }}</p>
            <p class="board-note">{{ outcome.note }}</p>
          </template>
          <p v-else-if="show!.current?.host" class="board-note host">{{ show!.current!.host }}</p>
        </template>
      </StageLayer>

      <!-- Your score. -->
      <StageLayer :box="[33, 56.5, 67, 66.5]" class="you-pill">
        You · {{ scores.you }} points
        <span v-if="screen === 'reveal' && outcome?.kind === 'right'" class="plus">+10</span>
      </StageLayer>

      <!-- Your podium. -->
      <StageLayer :box="[18.5, 67.5, 81.5, 96]" class="podium">
        <div class="narrow-scores" aria-label="Opponents">
          <span v-for="player in RIVALS" :key="player">{{ CONTESTANTS[player] }} <b>{{ scores[player] }}</b></span>
        </div>

        <template v-if="screen === 'practice'">
          <div v-if="practice !== 'done'" class="options">
            <button
              v-for="(option, index) in PRACTICE.options" :key="option" type="button" class="option"
              @click="practice = index === 0 ? 'done' : 'retry'"
            >
              <span class="letter">{{ LETTERS[index] }}</span> {{ option }}
            </button>
          </div>
          <div v-else class="podium-actions">
            <p class="podium-note">The reveal shows the answer and your points. Practice answers never count.</p>
            <button type="button" class="go" @click="practice = null">Return to game</button>
          </div>
        </template>

        <div v-else-if="screen === 'lobby'" class="podium-actions">
          <button type="button" class="go" :disabled="busy" @click="newShow">▶ New show</button>
          <p v-if="error" class="error" role="alert">{{ error }}</p>
        </div>

        <form v-else-if="screen === 'topic'" class="podium-actions column" @submit.prevent="chooseTopic(topic)">
          <label class="topic-field">
            <span class="sr-only">Topic</span>
            <input v-model="topic" maxlength="40" required placeholder="Type a topic, e.g. Science" autocomplete="off">
          </label>
          <div class="topic-row">
            <button v-for="name in TOPICS" :key="name" type="button" class="topic-chip" :class="{ on: topic === name }" @click="topic = name">{{ name }}</button>
          </div>
          <button class="go" :disabled="busy || !topic.trim()">{{ busy ? 'Writing questions…' : '▶ Start show' }}</button>
          <p v-if="error" class="error" role="alert">{{ error }}</p>
        </form>

        <template v-else-if="screen === 'question'">
          <div class="options">
            <div v-for="(option, index) in show!.current!.options" :key="option" class="anchor">
              <HintBubble v-if="hintOn && index === 0" @close="closeHint">Tap one answer on your podium.</HintBubble>
              <button
                type="button" class="option"
                :class="{ mine: picked === index }" :disabled="picked !== null || busy"
                @click="pick(index)"
              >
                <span v-if="picked === index" class="tag">Your pick</span>
                <span class="letter">{{ LETTERS[index] }}</span> {{ option }}
              </button>
            </div>
          </div>
          <p v-if="picked !== null" class="submitting" role="status"><span class="spinner" aria-hidden="true" /> Submitting…</p>
          <p v-if="error" class="error" role="alert">{{ error }}</p>
        </template>

        <template v-else-if="screen === 'reveal'">
          <p class="reveal-line">Reveal: <b>{{ shown!.options![shown!.correct!] }}.</b></p>
          <div class="options compact">
            <p v-for="(option, index) in shown!.options" :key="option" class="option" :class="optionMark(index)">
              <span class="letter">{{ LETTERS[index] }}</span> {{ option }}
              <span v-if="optionMark(index) === 'right'" class="mark">✓</span>
              <span v-else-if="optionMark(index) === 'wrong'" class="mark">✗</span>
            </p>
          </div>
          <button type="button" class="go next" :disabled="busy" @click="acknowledge">
            {{ show!.status === 'finished' && seen + 1 >= show!.history.length ? 'Final standings ▶' : 'Next round ▶' }}
          </button>
        </template>

        <div v-else-if="screen === 'skipped'" class="podium-actions">
          <button type="button" class="go" :disabled="busy" @click="acknowledge">Continue ▶</button>
        </div>

        <div v-else-if="screen === 'ready'" class="podium-actions">
          <button type="button" class="go" :disabled="busy" @click="startRound">▶ Start round {{ roundNumber }}</button>
          <p v-if="error" class="error" role="alert">{{ error }}</p>
        </div>

        <div v-else-if="screen === 'final'" class="podium-actions">
          <button type="button" class="ghost" @click="reviewing = 0">Review rounds</button>
          <button type="button" class="go" :disabled="busy" @click="newShow">▶ Play again</button>
        </div>

        <div v-else-if="screen === 'review'" class="podium-actions">
          <button type="button" class="ghost" aria-label="Previous round" @click="reviewRound(-1)">◀</button>
          <button type="button" class="go" @click="reviewing = null">← Back to standings</button>
          <button type="button" class="ghost" aria-label="Next round" @click="reviewRound(1)">▶</button>
        </div>
      </StageLayer>
    </GameStage>

    <section class="panel ranks">
      <h2>Leaderboard</h2>
      <LeaderBoard game="quiz" :refresh-key="show?.status === 'finished' ? show.id : undefined" />
    </section>
  </div>
</template>

<style scoped>
.quiz {
  --navy: #0f2a5f;
  --navy-deep: #0b1f47;
  --cyan: #2ff3ff;
  --gold: #ffc83d;
  --stage-ground: #0c1a3d;
  --how-bg: #0f2a5f;
  --how-edge: #ffc83d;
  --how-ink: #fff;
  --how-action: #ffc83d;
  --how-font: 'Fredoka Variable', system-ui, sans-serif;
  --bubble-bg: #fffbea;
  --bubble-edge: #ffc83d;
  --bubble-ink: #10204a;
}
.quiz :deep(.layer) { font-family: 'Fredoka Variable', system-ui, sans-serif; color: #fff; }
.quiz :deep(.how-dialog .primary) { color: #10204a; }
.how-layer { z-index: 3; }
p { margin: 0; max-width: none; }
button { font: inherit; cursor: pointer; }
button:disabled { cursor: not-allowed; }

/* Neon board */
.board {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: .5em;
  padding: 1em 1.6em;
  border: .3em solid var(--cyan);
  border-radius: 1.4em;
  background: radial-gradient(120% 90% at 50% 30%, #17407f, var(--navy) 70%);
  box-shadow: 0 0 1.2em .2em #2ff3ff88, inset 0 0 1.2em #2ff3ff44;
  text-align: center;
}
.board-bar {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: .9em;
  padding: .25em 1em;
  border-radius: 999px;
  background: #0a1c43;
  font-size: 1.15em;
  font-weight: 600;
}
.dots { display: inline-flex; gap: .3em; }
.dots i { width: .8em; height: .8em; border-radius: 50%; background: #8a97b5; }
.dots i.done { background: #2ff3ff; }
.dots i.now { background: #3ae374; box-shadow: 0 0 .5em #3ae374; }
.clock { padding: .05em .6em; border: .12em solid var(--cyan); border-radius: 999px; }
.clock.low { border-color: #ff5d6c; color: #ff8a95; }
.question { font-size: 2.3em; font-weight: 700; line-height: 1.15; text-wrap: balance; }
.question.big { font-size: 3em; color: var(--gold); text-shadow: 0 .08em 0 #b8860b; }
.question.small { font-size: 1.7em; }
.board-kicker { font-size: 1.2em; font-weight: 600; color: var(--cyan); }
.board-note { font-size: 1.15em; color: #cfe0ff; }
.host { font-style: italic; }
.banner { padding: .25em 1.2em; border-radius: 999px; font-size: 1.6em; font-weight: 700; }
.banner.right { background: #1f8f4e; box-shadow: 0 0 .8em #3ae37488; }
.banner.wrong { background: #b3263a; }
.banner.late { border: .12em solid #ff5d6c; background: #4a1530; color: #ffd6dc; }
.standings { list-style: none; padding: 0; margin: 0; width: min(100%, 22em); display: grid; gap: .35em; counter-reset: place; }
.standings li { counter-increment: place; display: flex; justify-content: space-between; padding: .3em .9em; border-radius: .6em; background: #0a1c43; font-size: 1.25em; }
.standings li::before { content: counter(place) '.'; margin-right: .6em; color: #8a97b5; }
.standings li span { flex: 1; text-align: left; }
.standings li.me { outline: .12em solid var(--gold); color: var(--gold); }
.review-row { display: flex; gap: .7em; align-items: stretch; }
.box { display: grid; gap: .1em; min-width: 6em; padding: .35em .9em; border: .14em solid var(--cyan); border-radius: .7em; background: #0a1c43; font-size: 1.3em; font-weight: 700; }
.box small { font-size: .65em; font-weight: 600; color: var(--cyan); }
.box.gold { border-color: var(--gold); }
.box.gold small { color: var(--gold); }
.box.points { display: grid; place-items: center; min-width: 3em; }

/* Score chips */
.score-chip {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: .3em;
  border: .2em solid var(--cyan);
  border-radius: 999px;
  background: #0b1f47;
  font-size: 1.7em;
  font-weight: 700;
  box-shadow: 0 0 .6em #2ff3ff66;
}
.their-pick { font-size: .6em; padding: .05em .4em; border-radius: 999px; background: #1a3570; }

/* Your pill */
.you-pill {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: .6em;
  border: .25em solid var(--cyan);
  border-radius: 999px;
  background: var(--navy-deep);
  font-size: 2.1em;
  font-weight: 700;
  box-shadow: 0 0 .7em #2ff3ff88;
}
.plus { padding: 0 .5em; border-radius: 999px; background: var(--gold); color: #10204a; font-size: .7em; }

/* Podium */
.podium {
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: .6em;
  padding: 1.1em 2.4em;
  border-radius: 1.6em 1.6em 0 0;
  background: linear-gradient(#17305f, #12284f);
  box-shadow: inset 0 .3em 0 #2a5ea8;
}
.narrow-scores { display: none; }
.options { display: grid; grid-template-columns: 1fr 1fr; gap: .8em 1.6em; }
.options.compact { gap: .5em 1.4em; }
.anchor { position: relative; }
.option {
  position: relative;
  display: flex;
  align-items: center;
  gap: .8em;
  width: 100%;
  min-height: 2.5em;
  padding: .2em 1.2em;
  border: .16em solid #e8eeff;
  border-radius: 1em;
  background: #10264f;
  color: #fff;
  font-size: 1.9em;
  font-weight: 600;
  text-align: left;
  transition: border-color .12s, box-shadow .12s, transform .08s;
}
.options.compact .option { font-size: 1.45em; min-height: 2.1em; }
button.option:hover:not(:disabled) { border-color: var(--cyan); box-shadow: 0 0 .6em #2ff3ff88; }
button.option:active:not(:disabled) { transform: translateY(.06em); }
button.option:disabled:not(.mine) { opacity: .55; }
.option.mine { border-color: var(--cyan); box-shadow: 0 0 .8em #2ff3ffaa; background: #14336a; }
.option.right { border-color: var(--gold); box-shadow: 0 0 .8em #ffc83d99; }
.option.wrong { border-color: #ff5d6c; box-shadow: 0 0 .8em #ff5d6c88; }
.letter { display: grid; place-items: center; flex: none; width: 1.5em; height: 1.5em; border: .1em solid currentColor; border-radius: 50%; font-size: .85em; }
.mark { margin-left: auto; font-size: 1.1em; }
.option.right .mark { color: var(--gold); }
.option.wrong .mark { color: #ff5d6c; }
.tag { position: absolute; top: -.95em; left: 1.2em; padding: .05em .6em; border-radius: .5em; background: var(--cyan); color: #06204a; font-size: .5em; font-weight: 700; }
.submitting { display: flex; align-items: center; justify-content: center; gap: .5em; font-size: 1.3em; font-weight: 600; }
.spinner { width: 1em; height: 1em; border: .15em dotted var(--cyan); border-radius: 50%; animation: spin 1s linear infinite; }
@keyframes spin { to { rotate: 1turn; } }
.reveal-line { text-align: center; font-size: 1.5em; }
.reveal-line b { color: var(--gold); }
.podium-actions { display: flex; flex-wrap: wrap; align-items: center; justify-content: center; gap: .8em 1.2em; }
.podium-actions.column { flex-direction: column; align-items: stretch; }
.podium-note { width: 100%; text-align: center; font-size: 1.2em; }
.go {
  min-height: 2.2em;
  padding: .2em 1.6em;
  border: 0;
  border-radius: 999px;
  background: linear-gradient(#ffd866, var(--gold));
  color: #10204a;
  font-size: 1.9em;
  font-weight: 700;
  box-shadow: 0 .15em 0 #b8860b, 0 0 .8em #ffc83d66;
}
.go.next { align-self: end; font-size: 1.5em; }
.go:disabled { opacity: .6; }
.ghost { min-height: 2.2em; padding: .2em 1.3em; border: .16em solid var(--cyan); border-radius: 999px; background: #0b1f47; color: #fff; font-size: 1.6em; font-weight: 600; }
.topic-field input {
  width: 100%;
  padding: .45em 1em;
  border: .16em solid var(--cyan);
  border-radius: 999px;
  background: #0b1f47;
  color: #fff;
  font: inherit;
  font-size: 1.5em;
}
.topic-field input::placeholder { color: #9fb2d9; }
.topic-field input:focus { outline: none; box-shadow: 0 0 .7em #2ff3ffaa; }
.topic-row { display: flex; flex-wrap: wrap; justify-content: center; gap: .6em; }
.topic-chip { padding: .25em 1em; border: .12em solid #8fb6ff; border-radius: 999px; background: transparent; color: #fff; font-size: 1.2em; }
.topic-chip.on { border-color: var(--gold); color: var(--gold); }
.error { color: #ffb4bd; font-weight: 600; text-align: center; }

.ranks { margin-top: 1.5rem; }

@container stage (max-width: 700px) {
  .board, .podium, .you-pill { border-radius: 1em; }
  .board { padding: 1em; }
  .question { font-size: 1.5em; }
  .question.big { font-size: 2em; }
  .you-pill { padding: .4em; font-size: 1.2em; }
  .podium { padding: 1em; }
  .narrow-scores { display: flex; justify-content: space-around; gap: .5em; font-size: .95em; color: #cfe0ff; }
  .narrow-scores b { color: #fff; }
  .options, .options.compact { grid-template-columns: 1fr; gap: .9em; }
  .option, .options.compact .option { font-size: 1.15em; }
  .go, .ghost { font-size: 1.15em; }
  .review-row { flex-wrap: wrap; justify-content: center; }
}
</style>
