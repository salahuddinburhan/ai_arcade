<script setup lang="ts">
import '@fontsource-variable/fraunces'

// Midnight Mansion, drawn from design/game-states/mansion. Each screen is one scene from the
// designs with the controls laid over the panel painted into it.
const { game, busy, error, resume, start, move, ask } = useMystery()
onMounted(resume)

type View = 'foyer' | 'suspects' | 'ask' | 'reply' | 'rooms' | 'found' | 'files' | 'fileResult' | 'notebook' | 'accuse'
type Practice = 'ask' | 'reply' | 'book'
const view = ref<View>('foyer')
const practice = ref<Practice>()
const suspectId = ref('')
const question = ref('')
const reply = ref({ asked: '', answer: '' })
const streaming = ref(false)
const roomId = ref('')
const found = ref<{ room: string; clues: string[] }>({ room: '', clues: [] })
const fileQuery = ref('')
const fileText = ref('')
const pick = reactive({ suspect: 0, weapon: 0 })

const ART = '/games/mystery'
const SCENES = {
  foyer: `${ART}/foyer.jpg`,
  thinking: `${ART}/thinking.jpg`,
  reading: `${ART}/reading.jpg`,
  library: `${ART}/library.jpg`,
  notebook: `${ART}/notebook.jpg`,
  accuse: `${ART}/accuse.jpg`,
  solved: `${ART}/solved.jpg`,
}

// What is on screen. The case itself decides first: a verdict or a pending accusation
// always wins over the screen the player was on.
const screen = computed(() => {
  if (practice.value) return `practice-${practice.value}`
  if (!game.value) return 'closed'
  if (game.value.status === 'won') return 'won'
  if (game.value.status === 'lost') return 'lost'
  if (game.value.pending_accusation) return 'confirm'
  return view.value
})

const scene = computed(() => {
  switch (screen.value) {
    case 'suspects': case 'ask': case 'reply': case 'rooms': case 'practice-ask': case 'practice-reply': return SCENES.thinking
    case 'files': case 'fileResult': return SCENES.reading
    case 'found': return found.value.clues.length ? SCENES.library : SCENES.thinking
    case 'notebook': case 'lost': case 'practice-book': return SCENES.notebook
    case 'accuse': case 'confirm': return SCENES.accuse
    case 'won': return SCENES.solved
    default: return SCENES.foyer
  }
})

// On narrow screens only a strip of the scene shows: the butler, without the logo, buttons or the
// open book painted into the art (the book holds the design's sample answer, not this case's).
const crop = computed(() => {
  if (scene.value === SCENES.foyer || scene.value === SCENES.thinking) return { x: 24, y: 12, w: 56, h: 50 }
  if (scene.value === SCENES.reading) return { x: 22, y: 10, w: 56, h: 54 }
  if (scene.value === SCENES.library) return { x: 0, y: 8, w: 84, h: 70 }
  if (scene.value === SCENES.accuse) return { x: 8, y: 20, w: 32, h: 40 }
  if (scene.value === SCENES.solved) return { x: 12, y: 20, w: 32, h: 40 }
  return { x: 0, y: 20, w: 32, h: 40 }
})

// Where the "How to play" button and the bottom panel sit in each scene, in % of the art.
const howBox = computed<[number, number, number, number]>(() => {
  if (scene.value === SCENES.foyer) return [82.4, 3, 99, 11.6]
  if (scene.value === SCENES.thinking) return [78.4, 2.6, 98.8, 11.6]
  if (scene.value === SCENES.solved) return [76.2, 1.6, 98.9, 11]
  return [75.6, 1.4, 98.9, 11.2]
})
const panelBox = computed<[number, number, number, number]>(() => {
  if (scene.value === SCENES.foyer) return [.5, 74, 99.5, 99.6]
  if (scene.value === SCENES.thinking) return [.5, 63.4, 99.5, 99.6]
  if (scene.value === SCENES.reading) return [.5, 67, 99.5, 99.6]
  if (scene.value === SCENES.library) return [.5, 79, 99.5, 99.6]
  return [.5, 80.4, 99.5, 99.6]
})

const suspects = computed(() => game.value?.suspects ?? [])
const weapons = computed(() => game.value?.weapons ?? [])
const chosen = computed(() => suspects.value.find(person => person.id === suspectId.value))
const nameOf = (list: { id: string; name: string }[], id?: string) => list.find(item => item.id === id)?.name ?? ''
const initials = (name: string) => name.split(/\s+/).map(part => part[0]).join('').slice(0, 2)
const TINTS = ['#6b4f8f', '#7c4a3a', '#3f5f6e', '#6e6a3a', '#7a3d5c']
const tint = (id: string) => TINTS[Math.max(0, suspects.value.findIndex(person => person.id === id)) % TINTS.length]
const weaponIcon = (name: string) => /key/i.test(name) ? 'key' : /shear|scissor/i.test(name) ? 'shears' : 'stone'
const roomIcon = (name: string) => ({ study: 'study', workshop: 'workshop', gallery: 'gallery', greenhouse: 'greenhouse' } as Record<string, string>)[name.toLowerCase()] ?? 'home'
const searched = (id: string) => game.value?.searched?.includes(id)

const accusedKey = computed(() => `mystery-accused:${game.value?.id}`)
const accused = computed(() => {
  if (!game.value || game.value.status === 'playing') return undefined
  try {
    return JSON.parse(sessionStorage.getItem(accusedKey.value) ?? 'null') as { suspect: string; weapon: string } | null
  } catch {
    return null
  }
})

function go(next: View) {
  error.value = ''
  view.value = next
}

async function openCase() {
  await start()
  if (!error.value) go('foyer')
}

function chooseSuspect(id: string) {
  suspectId.value = id
  question.value = ''
  go('ask')
}

async function askQuestion() {
  const asked = question.value.trim()
  reply.value = { asked, answer: '' }
  streaming.value = true
  // The reply screen opens at the first word, and the answer grows as the suspect speaks.
  await ask(suspectId.value, asked, (words) => {
    reply.value.answer += words
    view.value = 'reply'
  })
  streaming.value = false
  if (error.value) {
    view.value = 'ask'
    return
  }
  reply.value.answer = game.value!.history.at(-1)?.text ?? reply.value.answer
  view.value = 'reply'
}

async function searchRoom() {
  const before = new Set(game.value!.clues.map(clue => clue.id))
  const room = nameOf(game.value!.rooms, roomId.value)
  await move({ action: 'search', room: roomId.value })
  if (error.value) return
  found.value = { room, clues: game.value!.clues.filter(clue => !before.has(clue.id)).map(clue => clue.text) }
  view.value = 'found'
}

async function consultFiles() {
  await move({ action: 'files', question: fileQuery.value.trim() })
  if (error.value) return
  fileText.value = game.value!.history.at(-1)?.text ?? ''
  view.value = 'fileResult'
}
const noMatch = computed(() => !fileText.value || fileText.value.startsWith('No matching'))

function buildAccusation() {
  pick.suspect = 0
  pick.weapon = 0
  go('accuse')
}
const turn = (which: 'suspect' | 'weapon', step: number) => {
  const size = which === 'suspect' ? suspects.value.length : weapons.value.length
  pick[which] = (pick[which] + step + size) % size
}
async function reviewAccusation() {
  await move({ action: 'accuse', suspect: suspects.value[pick.suspect]!.id, weapon: weapons.value[pick.weapon]!.id })
}
async function confirmAccusation(confirm: boolean) {
  const pending = game.value!.pending_accusation
  if (confirm && pending) sessionStorage.setItem(accusedKey.value, JSON.stringify(pending))
  await move({ action: 'confirm', confirm })
  if (!error.value && !confirm) view.value = 'notebook'
}
async function newCase() {
  await start()
  if (!error.value) go('foyer')
}

const history = computed(() => [...(game.value?.history ?? [])].reverse())

// Idle hint on the foyer: "Choose someone to interview."
const foyerWaiting = computed(() => screen.value === 'foyer')
const hint = useIdleHint('mystery-foyer', foyerWaiting)

const howTo = [
  'Question suspects, search rooms and consult the case files to gather clues. You have twelve questions.',
  'Every clue and answer is kept in your case notebook.',
  'When you are sure, build an accusation: one suspect and one weapon. You can still back out before you confirm it.',
  'A confirmed accusation ends the case. Solve it with as few questions as you can to climb the leaderboard.',
]
</script>

<template>
  <div class="page mansion">
    <h1 class="sr-only">Midnight Mansion</h1>

    <GameStage :scene="scene" :crop="crop" label="Midnight Mansion">
      <StageLayer :box="howBox" class="how-layer">
        <HowToPlay title="How to play Midnight Mansion" :steps="howTo" practice @practice="practice = 'ask'" />
      </StageLayer>

      <!-- Practice tutorial: never reaches the server. -->
      <template v-if="screen === 'practice-ask'">
        <StageLayer :box="panelBox" class="parchment row">
          <div class="portrait" style="--tint: #5a6b7a">W</div>
          <div class="grow">
            <p class="tag">Practice interview · uses no questions</p>
            <h2>Ask the witness where they were when the clock struck twelve.</h2>
          </div>
          <button class="navy" type="button" @click="practice = 'reply'">Ask the witness</button>
        </StageLayer>
      </template>
      <template v-else-if="screen === 'practice-reply'">
        <StageLayer :box="panelBox" class="parchment row">
          <div class="portrait" style="--tint: #5a6b7a">W</div>
          <div class="grow">
            <p class="tag">The witness says</p>
            <h2>“I was in the hall.”</h2>
            <p>Every reply is written into your case notebook.</p>
          </div>
          <button class="soft" type="button" @click="practice = 'book'"><MansionIcon name="notebook" /> Open notebook</button>
        </StageLayer>
      </template>
      <template v-else-if="screen === 'practice-book'">
        <StageLayer :box="[29.3, 13, 98.6, 81]" class="book">
          <div class="page-left">
            <h2><MansionIcon name="notebook" /> Practice notebook</h2>
            <h3>Collected clues</h3>
            <ul class="clues"><li><MansionIcon name="chat" /> Witness testimony: they were in the hall at midnight.</li></ul>
          </div>
          <div class="page-right">
            <h3>How it works</h3>
            <p>Real clues from questions, rooms and files appear here. Use them to build your accusation.</p>
          </div>
        </StageLayer>
        <StageLayer :box="panelBox" class="parchment center">
          <button class="navy wide" type="button" @click="practice = undefined">Return to game</button>
        </StageLayer>
      </template>

      <!-- No case open yet. -->
      <template v-else-if="screen === 'closed'">
        <StageLayer :box="panelBox" class="parchment column">
          <h2 class="title"><span>The Clockmaker's Last Hour</span></h2>
          <div class="actions">
            <p>A new case gives you twelve questions. It is saved, so you can come back to it.</p>
            <button class="navy" type="button" :disabled="busy" @click="openCase">Open the case</button>
          </div>
          <p v-if="error" class="error" role="alert">{{ error }}</p>
        </StageLayer>
      </template>

      <!-- Foyer: where will you start? -->
      <template v-else-if="screen === 'foyer'">
        <StageLayer :box="panelBox" class="parchment foyer">
          <button class="soft notebook-button" type="button" @click="go('notebook')">
            <MansionIcon name="notebook" class="big-icon" /> <span>Case<br>notebook</span>
          </button>
          <div class="divider" />
          <div class="grow column">
            <h2 class="title"><span>Where will you start?</span></h2>
            <div class="actions three">
              <div class="anchor">
                <HintBubble v-if="hint.visible.value" @close="hint.dismiss">Choose someone to interview.</HintBubble>
                <button class="navy" type="button" :disabled="!game!.questions_left" @click="go('suspects')">Question a suspect</button>
              </div>
              <button class="soft" type="button" @click="roomId = ''; go('rooms')">Search a room</button>
              <button class="soft" type="button" @click="go('files')">Consult files</button>
            </div>
          </div>
          <p class="chip">{{ game!.questions_left }} of 12 questions left</p>
        </StageLayer>
      </template>

      <!-- Choose a suspect. -->
      <template v-else-if="screen === 'suspects'">
        <StageLayer :box="panelBox" class="parchment column">
          <h2 class="title"><span>Choose a suspect</span></h2>
          <div class="pickers">
            <button class="soft back" type="button" @click="go('foyer')"><MansionIcon name="back" /> Back</button>
            <button v-for="person in suspects" :key="person.id" class="suspect" type="button" @click="chooseSuspect(person.id)">
              <span class="portrait small" :style="{ '--tint': tint(person.id) }">{{ initials(person.name) }}</span>
              <span><strong>{{ person.name }}</strong><small>{{ person.role }}</small></span>
            </button>
          </div>
        </StageLayer>
      </template>

      <!-- Ask a question. -->
      <template v-else-if="screen === 'ask'">
        <StageLayer :box="panelBox" class="parchment row">
          <div class="portrait-card">
            <div class="portrait" :style="{ '--tint': tint(suspectId) }">{{ initials(chosen?.name ?? '') }}</div>
            <strong>{{ chosen?.name }}</strong><small>{{ chosen?.role }}</small>
          </div>
          <form class="grow column" @submit.prevent="askQuestion">
            <div class="split">
              <h2><label for="question">Ask a question</label></h2>
              <p class="chip">Questions remaining: <b>{{ game!.questions_left }}</b></p>
            </div>
            <input id="question" v-model="question" class="paper-input" maxlength="200" required placeholder="Type your question here…" autocomplete="off">
            <p v-if="error" class="error" role="alert">{{ error }}</p>
            <div class="actions">
              <button class="soft" type="button" @click="go('suspects')"><MansionIcon name="back" /> Back</button>
              <button class="navy grow" :disabled="busy || !question.trim()">{{ busy ? 'Asking…' : 'Ask' }}</button>
            </div>
          </form>
        </StageLayer>
      </template>

      <!-- The suspect's reply. -->
      <template v-else-if="screen === 'reply'">
        <StageLayer :box="panelBox" class="parchment row">
          <div class="portrait-card">
            <div class="portrait" :style="{ '--tint': tint(suspectId) }">{{ initials(chosen?.name ?? '') }}</div>
            <strong>{{ chosen?.name }}</strong><small>{{ chosen?.role }}</small>
          </div>
          <div class="grow column">
            <p class="tag">You asked: {{ reply.asked }}</p>
            <h2 class="quote" aria-live="polite">“{{ reply.answer }}<span v-if="streaming" class="typing">…</span>”</h2>
            <p v-if="streaming" class="recorded">{{ chosen?.name }} is answering…</p>
            <p v-else class="recorded"><MansionIcon name="check" /> Recorded in your notebook. {{ game!.questions_left }} questions left.</p>
            <div class="actions">
              <button class="navy" type="button" :disabled="streaming || !game!.questions_left" @click="question = ''; go('ask')">Ask another</button>
              <button class="soft" type="button" @click="go('notebook')"><MansionIcon name="notebook" /> Open notebook</button>
              <button class="soft" type="button" @click="go('foyer')"><MansionIcon name="home" /> Back to foyer</button>
            </div>
          </div>
        </StageLayer>
      </template>

      <!-- Choose a room. -->
      <template v-else-if="screen === 'rooms'">
        <StageLayer :box="panelBox" class="parchment column">
          <h2 class="title"><span>Choose room</span></h2>
          <form class="pickers" @submit.prevent="searchRoom">
            <button class="soft back" type="button" @click="go('foyer')"><MansionIcon name="back" /> Back</button>
            <button
              v-for="room in game!.rooms" :key="room.id" type="button" class="room"
              :class="{ on: roomId === room.id }" :aria-pressed="roomId === room.id" @click="roomId = room.id"
            >
              <MansionIcon :name="roomIcon(room.name)" class="big-icon" />
              <span>{{ room.name }}</span>
              <small v-if="searched(room.id)">Searched</small>
            </button>
            <div class="divider" />
            <button class="navy" :disabled="busy || !roomId"><MansionIcon name="search" /> {{ busy ? 'Searching…' : 'Search room' }}</button>
          </form>
          <p v-if="error" class="error" role="alert">{{ error }}</p>
        </StageLayer>
      </template>

      <!-- What the search found. -->
      <template v-else-if="screen === 'found'">
        <StageLayer v-if="found.clues.length" :box="[52, 13, 97.5, 46]" class="card fit">
          <h3><MansionIcon name="search" /> Found in the {{ found.room }}</h3>
          <ul class="clues"><li v-for="clue in found.clues" :key="clue">{{ clue }}</li></ul>
        </StageLayer>
        <StageLayer v-else :box="[55, 13, 97, 55]" class="card empty">
          <MansionIcon name="folder" class="huge-icon" />
          <div>
            <h3>Nothing new</h3>
            <p>You have already searched the {{ found.room }}. Its clues are in your notebook.</p>
          </div>
        </StageLayer>
        <StageLayer :box="panelBox" class="parchment row">
          <p v-if="found.clues.length" class="badge good"><MansionIcon name="check" /> Clue recorded.</p>
          <p v-else class="badge">Already searched</p>
          <div class="divider" />
          <div class="actions grow">
            <button class="soft" type="button" @click="go('notebook')"><MansionIcon name="notebook" /> Open notebook</button>
            <button class="soft" type="button" @click="go('rooms')">Search another room</button>
            <button class="navy" type="button" @click="go('foyer')"><MansionIcon name="home" /> Back to foyer</button>
          </div>
        </StageLayer>
      </template>

      <!-- Consult the case files. -->
      <template v-else-if="screen === 'files'">
        <StageLayer :box="panelBox" class="parchment column">
          <h2 class="title"><span>Consult files</span></h2>
          <form class="actions" @submit.prevent="consultFiles">
            <button class="soft" type="button" @click="go('foyer')"><MansionIcon name="back" /> Back</button>
            <label class="search-field grow">
              <MansionIcon name="search" />
              <span class="sr-only">Search the case files</span>
              <input v-model="fileQuery" maxlength="200" required placeholder="Library, clock, eleven…" autocomplete="off">
              <button v-if="fileQuery" type="button" class="clear" aria-label="Clear search" @click="fileQuery = ''">×</button>
            </label>
            <button class="navy" :disabled="busy || !fileQuery.trim()">{{ busy ? 'Searching…' : 'Search files' }}</button>
          </form>
          <p v-if="error" class="error" role="alert">{{ error }}</p>
        </StageLayer>
      </template>

      <template v-else-if="screen === 'fileResult'">
        <StageLayer v-if="noMatch" :box="[54, 12, 97.5, 60]" class="card empty">
          <MansionIcon name="folder" class="huge-icon" />
          <div>
            <h3><MansionIcon name="search" /> Empty search</h3>
            <p>No matching evidence for “{{ fileQuery }}”.</p>
          </div>
        </StageLayer>
        <StageLayer v-else :box="[2, 12, 36.5, 64]" class="card scroll">
          <h3><MansionIcon name="files" /> Case files: “{{ fileQuery }}”</h3>
          <p class="passages">{{ fileText }}</p>
        </StageLayer>
        <StageLayer :box="panelBox" class="parchment column">
          <h2 class="title"><span>{{ noMatch ? 'Nothing found' : 'File match' }}</span></h2>
          <div class="actions">
            <button class="soft" type="button" @click="go('files')"><MansionIcon name="pencil" /> Edit search</button>
            <button v-if="!noMatch" class="soft" type="button" @click="go('notebook')"><MansionIcon name="notebook" /> Open notebook</button>
            <button class="navy" type="button" @click="go('foyer')"><MansionIcon name="home" /> Back to foyer</button>
          </div>
        </StageLayer>
      </template>

      <!-- Case notebook. -->
      <template v-else-if="screen === 'notebook'">
        <StageLayer :box="[29.3, 13, 98.6, 81]" class="book">
          <div class="page-left">
            <h2><MansionIcon name="notebook" /> Case notebook</h2>
            <h3>Collected clues</h3>
            <ul v-if="game!.clues.length" class="clues">
              <li v-for="clue in game!.clues" :key="clue.id"><MansionIcon name="search" /> {{ clue.text }}</li>
            </ul>
            <p v-else class="muted">No clues yet. Search a room to find some.</p>
          </div>
          <div class="page-right">
            <h3 class="ribbon">Case history</h3>
            <ol v-if="history.length" class="timeline">
              <li v-for="(line, index) in history" :key="index"><b>{{ line.speaker }}</b> {{ line.text }}</li>
            </ol>
            <p v-else class="muted">Nothing yet. Question a suspect to begin.</p>
          </div>
        </StageLayer>
        <StageLayer :box="panelBox" class="parchment center">
          <button class="soft" type="button" @click="go('foyer')"><MansionIcon name="home" /> Back to foyer</button>
          <button class="navy wide" type="button" @click="buildAccusation"><MansionIcon name="gavel" /> Make accusation</button>
        </StageLayer>
      </template>

      <!-- Build an accusation. -->
      <template v-else-if="screen === 'accuse'">
        <StageLayer :box="[29.3, 13, 98.6, 81]" class="book">
          <h2 class="book-title"><MansionIcon name="scales" /> Build accusation</h2>
          <div class="page-left center-page">
            <h3>Suspect</h3>
            <div class="carousel">
              <button class="arrow" type="button" aria-label="Previous suspect" @click="turn('suspect', -1)">‹</button>
              <div class="portrait framed" :style="{ '--tint': tint(suspects[pick.suspect]!.id) }">{{ initials(suspects[pick.suspect]!.name) }}</div>
              <button class="arrow" type="button" aria-label="Next suspect" @click="turn('suspect', 1)">›</button>
            </div>
            <p class="pick-name" aria-live="polite">{{ suspects[pick.suspect]!.name }}</p>
          </div>
          <div class="page-right center-page">
            <h3>Weapon</h3>
            <div class="carousel">
              <button class="arrow" type="button" aria-label="Previous weapon" @click="turn('weapon', -1)">‹</button>
              <div class="portrait framed weapon"><MansionIcon :name="weaponIcon(weapons[pick.weapon]!.name)" /></div>
              <button class="arrow" type="button" aria-label="Next weapon" @click="turn('weapon', 1)">›</button>
            </div>
            <p class="pick-name" aria-live="polite">{{ weapons[pick.weapon]!.name }}</p>
          </div>
        </StageLayer>
        <StageLayer :box="panelBox" class="parchment center">
          <button class="soft" type="button" @click="go('notebook')"><MansionIcon name="back" /> Back to notebook</button>
          <button class="navy wide" type="button" :disabled="busy" @click="reviewAccusation"><MansionIcon name="search" /> Review accusation</button>
          <p v-if="error" class="error" role="alert">{{ error }}</p>
        </StageLayer>
      </template>

      <!-- Confirm the accusation. -->
      <template v-else-if="screen === 'confirm'">
        <StageLayer :box="[29.3, 13, 98.6, 81]" class="book">
          <h2 class="book-title"><MansionIcon name="scales" /> Confirm accusation</h2>
          <div class="page-left center-page">
            <div class="portrait framed" :style="{ '--tint': tint(game!.pending_accusation!.suspect) }">{{ initials(nameOf(suspects, game!.pending_accusation!.suspect)) }}</div>
            <p class="label">Suspect</p>
            <p class="pick-name">{{ nameOf(suspects, game!.pending_accusation!.suspect) }}</p>
          </div>
          <div class="page-right center-page">
            <div class="portrait framed weapon"><MansionIcon :name="weaponIcon(nameOf(weapons, game!.pending_accusation!.weapon))" /></div>
            <p class="label">Weapon</p>
            <p class="pick-name">{{ nameOf(weapons, game!.pending_accusation!.weapon) }}</p>
          </div>
        </StageLayer>
        <StageLayer :box="panelBox" class="parchment center">
          <p class="warn">This ends the case.</p>
          <button class="navy" type="button" :disabled="busy" @click="confirmAccusation(true)">Confirm accusation</button>
          <button class="soft" type="button" :disabled="busy" @click="confirmAccusation(false)">Keep investigating</button>
          <p v-if="error" class="error" role="alert">{{ error }}</p>
        </StageLayer>
      </template>

      <!-- Verdicts. -->
      <template v-else-if="screen === 'won'">
        <StageLayer :box="[42, 14.4, 97.8, 78.4]" class="book single">
          <h2 class="banner good"><MansionIcon name="check" /> Case solved</h2>
          <div v-if="accused" class="summary">
            <div class="portrait framed" :style="{ '--tint': tint(accused.suspect) }">{{ initials(nameOf(suspects, accused.suspect)) }}</div>
            <p><span class="label">Suspect:</span> <b>{{ nameOf(suspects, accused.suspect) }}</b></p>
            <div class="portrait framed weapon"><MansionIcon :name="weaponIcon(nameOf(weapons, accused.weapon))" /></div>
            <p><span class="label">Weapon:</span> <b>{{ nameOf(weapons, accused.weapon) }}</b></p>
          </div>
          <p class="muted">Solved with {{ game!.questions_used }} {{ game!.questions_used === 1 ? 'question' : 'questions' }}.</p>
        </StageLayer>
        <StageLayer :box="[46, 77, 94.2, 93.2]" class="plain">
          <button class="navy fill" type="button" :disabled="busy" @click="newCase">Start a new case</button>
        </StageLayer>
      </template>

      <template v-else-if="screen === 'lost'">
        <StageLayer :box="[29.3, 13, 98.6, 81]" class="book single">
          <h2 class="banner bad"><MansionIcon name="cross" /> Incorrect accusation</h2>
          <template v-if="accused">
            <p class="center-text">Your accusation was:</p>
            <div class="summary">
              <div class="portrait framed" :style="{ '--tint': tint(accused.suspect) }">{{ initials(nameOf(suspects, accused.suspect)) }}</div>
              <p><span class="label">Suspect:</span> <b>{{ nameOf(suspects, accused.suspect) }}</b></p>
              <div class="portrait framed weapon"><MansionIcon :name="weaponIcon(nameOf(weapons, accused.weapon))" /></div>
              <p><span class="label">Weapon:</span> <b>{{ nameOf(weapons, accused.weapon) }}</b></p>
            </div>
          </template>
          <p class="center-text muted">The case is closed. The culprit got away this time.</p>
        </StageLayer>
        <StageLayer :box="panelBox" class="parchment center">
          <button class="navy wide" type="button" :disabled="busy" @click="newCase">Start a new case</button>
        </StageLayer>
      </template>
    </GameStage>

    <section class="panel ranks">
      <h2>Leaderboard</h2>
      <LeaderBoard game="mystery" :refresh-key="game?.status" />
    </section>
  </div>
</template>

<style scoped>
.mansion {
  --paper: #fbdeb7;
  --paper-hi: #fff0d6;
  --edge: #bc8a60;
  --brown: #3a2418;
  --navy: #2a2657;
  --navy-hi: #3b3678;
  --gold: #e8c27a;
  --stage-ground: #221a2e;
  --how-bg: #fbe6c6;
  --how-edge: #c99a62;
  --how-ink: #2b2141;
  --how-action: #2a2657;
  --how-font: 'Fraunces Variable', Georgia, serif;
  --bubble-bg: #fff4dc;
  --bubble-edge: #e6b45a;
  --bubble-ink: #3b2414;
}
.mansion :deep(.layer) { font-family: 'Fraunces Variable', Georgia, serif; color: var(--brown); }
.how-layer { z-index: 3; }

/* Panels */
.parchment {
  display: flex;
  gap: 1.1em;
  padding: .9em 1.6em;
  border: .22em solid var(--edge);
  border-radius: 1.1em;
  background: linear-gradient(var(--paper-hi), var(--paper));
  box-shadow: inset 0 0 0 .25em #fff6, 0 .4em 1em #0006;
}
.parchment.row { align-items: center; }
.parchment.column, .column { display: flex; flex-direction: column; justify-content: center; gap: .55em; }
.parchment.center { align-items: center; justify-content: center; flex-wrap: wrap; }
.parchment.foyer { align-items: center; }
.book {
  display: grid;
  grid-template-columns: 1fr 1fr;
  grid-template-rows: auto 1fr;
  gap: 0 2.4em;
  padding: 1.4em 2.2em;
  border: .45em solid #6a3b22;
  border-radius: 1em;
  background:
    linear-gradient(90deg, transparent 49.3%, #0000001f 50%, transparent 50.7%),
    linear-gradient(var(--paper-hi), #f6d7aa);
  box-shadow: 0 .6em 1.4em #000a, inset 0 0 1.2em #b0804a55;
}
.book.single { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: .6em; background: linear-gradient(var(--paper-hi), #f6d7aa); }
.book-title { grid-column: 1 / -1; text-align: center; }
.page-left, .page-right { min-height: 0; overflow: auto; grid-row: 2; }
.book > .page-left:first-child, .book > .page-left:first-child + .page-right { grid-row: 1 / -1; }
.center-page { display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center; }
.card {
  padding: 1em 1.3em;
  border: .2em solid var(--edge);
  border-radius: 1em;
  background: linear-gradient(var(--paper-hi), var(--paper));
  box-shadow: 0 .5em 1.2em #0008;
  overflow: auto;
}
.card.empty { display: flex; align-items: center; gap: 1em; }
.plain { display: flex; }

/* Type */
h2 { font-size: 1.55em; font-weight: 700; margin: 0; line-height: 1.15; color: var(--brown); }
h3 { font-size: 1.2em; font-weight: 700; margin: 0 0 .4em; color: var(--brown); }
p { margin: 0; max-width: none; }
.title { display: flex; align-items: center; gap: 1em; text-align: center; font-size: 1.6em; }
.title::before, .title::after { content: ''; flex: 1; height: .08em; background: #6a4a3a; opacity: .55; }
.tag { font-size: .95em; color: #6b4a36; font-style: italic; }
.quote { font-size: 1.45em; font-style: italic; }
.muted { color: #6b4a36; }
.label { color: #6b4a36; }
.warn { font-weight: 700; color: #8a2a1a; }
.error { color: #9b1c1c; font-weight: 700; font-family: var(--body); font-size: .95em; }
.center-text { text-align: center; }
.chip {
  flex: none;
  align-self: start;
  padding: .3em .8em;
  border: .12em solid var(--edge);
  border-radius: 999px;
  background: #fff4e0;
  font-size: .9em;
  font-weight: 600;
}
.chip b { font-size: 1.3em; }
.split { display: flex; align-items: center; justify-content: space-between; gap: 1em; }

/* Buttons */
.actions { display: flex; flex-wrap: wrap; align-items: center; gap: .8em; }
.actions.three > * { flex: 1; }
.actions.three button { font-size: 1.45em; white-space: nowrap; min-height: 2.3em; }
.parchment.foyer > .chip { position: absolute; top: .7em; right: 1.2em; }
.parchment.foyer .title { font-size: 2em; }
.notebook-button { font-size: 1.3em; }
.actions.three .anchor > button { width: 100%; }
.anchor { position: relative; }
button { font: inherit; cursor: pointer; }
button:disabled { opacity: .55; cursor: not-allowed; }
.navy, .soft {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: .45em;
  min-height: 2.6em;
  padding: .45em 1.3em;
  border-radius: .7em;
  font-size: 1.3em;
  font-weight: 600;
  line-height: 1.1;
  transition: transform .08s, filter .08s;
}
.navy {
  border: .14em solid var(--gold);
  background: linear-gradient(var(--navy-hi), var(--navy));
  color: #fff4dd;
  box-shadow: 0 .2em 0 #15123a, 0 .35em .7em #0005;
}
.soft {
  border: .14em solid var(--edge);
  background: linear-gradient(#fff3df, #f6dcb7);
  color: var(--brown);
  box-shadow: 0 .2em 0 #b58456, 0 .35em .7em #0003;
}
.navy:hover:not(:disabled), .soft:hover:not(:disabled) { filter: brightness(1.08); }
.navy:active:not(:disabled), .soft:active:not(:disabled) { transform: translateY(.12em); }
.wide { min-width: 45%; }
.fill { width: 100%; height: 100%; font-size: 1.6em; border-radius: 1em; }
.notebook-button { min-height: 4.2em; text-align: left; font-size: 1.1em; }
.big-icon { width: 2em; height: 2em; }
.huge-icon { width: 4.5em; height: 4.5em; color: #b08a62; }
.divider { align-self: stretch; width: .1em; background: #6a4a3a40; }
.grow { flex: 1; min-width: 0; }

/* Pickers */
.pickers { flex: 1; min-height: 0; display: flex; gap: .7em; align-items: stretch; }
.parchment.column > .title { flex: none; }
.pickers .back { flex: none; }
.suspect, .room {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: center;
  gap: .6em;
  padding: .45em .7em;
  border: .14em solid var(--edge);
  border-radius: .8em;
  background: linear-gradient(#fff3df, #f6dcb7);
  color: var(--brown);
  text-align: left;
}
.suspect { flex-direction: column; justify-content: center; text-align: center; gap: .35em; }
.suspect span:last-child { display: grid; min-width: 0; }
.suspect strong { font-size: 1.2em; line-height: 1.1; }
.suspect small, .room small { font-size: .8em; color: #6b4a36; }
.suspect:hover, .room:hover { border-color: var(--navy); }
.room { flex-direction: column; justify-content: center; gap: .2em; text-align: center; font-weight: 600; font-size: 1.3em; }
.room.on { background: linear-gradient(var(--navy-hi), var(--navy)); border-color: var(--gold); color: #fff4dd; }
.room.on small { color: #e9d9c0; }

/* Portraits */
.portrait {
  display: grid;
  place-items: center;
  flex: none;
  width: 4.6em;
  height: 5.4em;
  border: .2em solid var(--gold);
  border-radius: .6em;
  background: radial-gradient(circle at 50% 35%, color-mix(in srgb, var(--tint, #5a4a7a) 70%, white), var(--tint, #5a4a7a) 70%);
  color: #fff4dd;
  font-size: 1.4em;
  font-weight: 700;
  box-shadow: inset 0 0 0 .12em #0004;
}
.portrait.small { width: 3.2em; height: 3.6em; font-size: 1.25em; }
.portrait.framed { width: 4.2em; height: 4.6em; font-size: 1.9em; }
.portrait.weapon { background: radial-gradient(circle at 50% 40%, #5a4e78, #2c2546 70%); color: var(--gold); }
.portrait.weapon .icon { width: 1.4em; height: 1.4em; }
.portrait-card { display: grid; justify-items: center; gap: .15em; text-align: center; padding: .4em .6em; }
.portrait-card small { color: #6b4a36; }
.pick-name { font-size: 1.35em; font-weight: 700; margin-top: .3em; }
.carousel { display: flex; align-items: center; gap: .8em; }
.arrow {
  width: 2em;
  height: 2em;
  border: .14em solid var(--edge);
  border-radius: 50%;
  background: #fff3df;
  color: var(--brown);
  font-size: 1.3em;
  line-height: 1;
}

/* Lists */
.clues { list-style: none; padding: 0; margin: 0; display: grid; gap: .5em; }
.clues li { display: flex; gap: .5em; align-items: baseline; padding-bottom: .45em; border-bottom: .06em solid #6a4a3a40; }
.timeline { list-style: none; padding: 0 0 0 1.1em; margin: 0; border-left: .14em solid #6a4a3a; display: grid; gap: .55em; }
.timeline li { position: relative; font-size: .95em; white-space: pre-line; }
.timeline li::before { content: ''; position: absolute; left: -1.5em; top: .35em; width: .65em; height: .65em; border: .14em solid #6a4a3a; border-radius: 50%; background: var(--paper-hi); }
.timeline b { display: block; }
.ribbon { padding: .2em .6em; border-radius: .4em; background: #e9c99c; text-align: center; }
.passages { white-space: pre-line; font-size: .95em; }
.scroll { overflow: auto; }
.summary { display: grid; grid-template-columns: auto 1fr; gap: .6em 1em; align-items: center; font-size: 1.45em; }
.summary .portrait.framed { font-size: 1.2em; }

/* Badges and banners */
.badge { display: inline-flex; align-items: center; gap: .4em; padding: .5em 1.1em; border-radius: .7em; background: #efe1c8; font-size: 1.35em; font-weight: 700; }
.badge.good { background: linear-gradient(#2f6b3a, #1f4f2a); color: #f3ffe9; border: .12em solid var(--gold); }
.recorded { display: flex; gap: .4em; align-items: center; color: #2f6b3a; font-weight: 600; }
.banner {
  display: flex;
  align-items: center;
  gap: .5em;
  padding: .3em 1.4em;
  color: #fff;
  font-size: 1.7em;
  clip-path: polygon(0 0, 100% 0, 96% 50%, 100% 100%, 0 100%, 4% 50%);
}
.banner.good { background: #3f7a3e; }
.banner.bad { background: #a8322a; }

/* Search field */
.search-field {
  display: flex;
  align-items: center;
  gap: .5em;
  min-height: 2.6em;
  padding: 0 .9em;
  border: .14em solid var(--edge);
  border-radius: .7em;
  background: #fff8ec;
}
.search-field input, .paper-input {
  flex: 1;
  min-width: 0;
  border: 0;
  background: transparent;
  color: var(--brown);
  font: inherit;
  font-size: 1.25em;
}
.search-field input:focus { outline: none; }
.search-field:focus-within, .paper-input:focus { outline: .15em solid var(--navy); outline-offset: .1em; }
.paper-input { padding: .6em .9em; border: .14em solid var(--edge); border-radius: .7em; background: #fff8ec; }
.clear { border: 0; background: none; color: #6b4a36; font-size: 1.4em; line-height: 1; }

.ranks { margin-top: 1.5rem; }
.ranks h2 { color: var(--ink); }
.fit { height: auto !important; max-height: var(--h); }

/* Narrow screens: the panels stack under a strip of the scene. */
@container stage (max-width: 700px) {
  .parchment, .parchment.row, .parchment.foyer { flex-direction: column; align-items: stretch; padding: 1em; }
  .divider { display: none; }
  .pickers { flex-wrap: wrap; }
  .suspect, .room { flex: 1 1 45%; }
  .actions > * { flex: 1 1 auto; }
  .book { grid-template-columns: 1fr; padding: 1em; gap: 1em; }
  .page-left, .page-right { grid-row: auto !important; }
  .book-title { grid-column: auto; }
  .wide { min-width: 0; }
  .chip, .parchment.foyer > .chip { position: static; align-self: start; }
  .actions.three { flex-direction: column; }
  .pickers > .back { flex: 0 0 100%; padding: .5em 1em; }
  .actions.three button { font-size: 1.1em; }
  .fill { font-size: 1.2em; padding: .8em; }
}
</style>
