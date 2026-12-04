<script setup lang="ts">
import '@fontsource-variable/fredoka'

// Fridge Wars, drawn from design/game-states/kitchen. The order ticket covers the ticket
// painted into the kitchen scene and changes as the dish moves from station to station.
const { game, busy, error, resume, cook } = useKitchen()
onMounted(resume)

const ART = '/games/kitchen'
const SCENES = { kitchen: `${ART}/kitchen.jpg`, served: `${ART}/served.jpg`, recipe: `${ART}/recipe.jpg` }
const MAX_ITEMS = 12
const ALLERGY_GROUPS = ['peanut', 'dairy', 'egg', 'sesame']

const ingredients = ref<string[]>([])
const allergies = ref<string[]>([])
const newItem = ref('')
const newAllergy = ref('')
const editing = ref(false)
const showRecipe = ref(false)
const practice = ref(0)
const practiceItems = ref(['rice', 'tomato', 'spinach'])

const status = computed(() => game.value?.status ?? 'ready')
const screen = computed(() => {
  if (practice.value) return 'practice'
  if (!game.value || editing.value || status.value === 'ready') return 'order'
  if (showRecipe.value && game.value.result?.recipe) return 'recipe'
  return status.value
})
const scene = computed(() => screen.value === 'served' ? SCENES.served : screen.value === 'recipe' ? SCENES.recipe : SCENES.kitchen)
// On narrow screens only a strip shows: the chef and nutritionist at work, or the fridge
// beside the recipe card (the card in the art carries the design's sample recipe).
const crop = computed(() => scene.value === SCENES.recipe ? { x: 0, y: 8, w: 26, h: 30 } : { x: 8, y: 14, w: 46, h: 31 })

// Fill the ticket from the last order when the page opens or a dish comes back.
watch(() => game.value?.id, () => {
  if (game.value?.ingredients.length && !ingredients.value.length) {
    ingredients.value = [...game.value.ingredients]
    allergies.value = [...game.value.allergies]
  }
}, { immediate: true })

const FOOD_ICONS: Record<string, string> = {
  rice: '🍚', tomato: '🍅', spinach: '🥬', lettuce: '🥬', egg: '🥚', eggs: '🥚', cheese: '🧀', milk: '🥛', butter: '🧈',
  carrot: '🥕', onion: '🧅', garlic: '🧄', chicken: '🍗', fish: '🐟', salmon: '🐟', tuna: '🐟', pasta: '🍝', noodles: '🍜',
  potato: '🥔', mushroom: '🍄', chili: '🌶️', pepper: '🫑', broccoli: '🥦', lemon: '🍋', bread: '🍞', beans: '🫘', corn: '🌽',
  apple: '🍎', banana: '🍌', avocado: '🥑', cucumber: '🥒', beef: '🥩', shrimp: '🦐', peanut: '🥜', peanuts: '🥜', tofu: '🧈',
  yogurt: '🥛', honey: '🍯', basil: '🌿', herbs: '🌿', sesame: '🌰', flour: '🌾', oats: '🌾', bacon: '🥓', sausage: '🌭',
}
const icon = (item: string) => FOOD_ICONS[item.toLowerCase()] ?? FOOD_ICONS[item.toLowerCase().replace(/s$/, '')] ?? '🥫'
const clean = (text: string) => text.trim().toLowerCase().replace(/\s+/g, ' ')

function addAll(list: string[], text: string, limit: number) {
  for (const part of text.split(',')) {
    const item = clean(part)
    if (item && !list.includes(item) && list.length < limit) list.push(item)
  }
}
function addIngredient() {
  addAll(ingredients.value, newItem.value, MAX_ITEMS)
  newItem.value = ''
}
function addAllergy() {
  addAll(allergies.value, newAllergy.value, 8)
  newAllergy.value = ''
}
const without = (list: string[], item: string) => list.filter(entry => entry !== item)
const removeIngredient = (item: string) => { ingredients.value = without(ingredients.value, item) }
const removeAllergy = (item: string) => { allergies.value = without(allergies.value, item) }
const toggleAllergy = (item: string) => allergies.value.includes(item) ? removeAllergy(item) : allergies.value.push(item)
// A comma or Enter turns what was typed into a chip.
function chipKey(event: KeyboardEvent, add: () => void) {
  if (event.key === ',' || event.key === 'Enter') {
    event.preventDefault()
    add()
  }
}

async function sendOrder() {
  if (newItem.value) addIngredient()
  if (newAllergy.value) addAllergy()
  if (!ingredients.value.length) {
    error.value = 'Add at least one ingredient.'
    return
  }
  await cook([...ingredients.value], [...allergies.value])
  if (!error.value) {
    editing.value = false
    showRecipe.value = false
  }
}
function editOrder() {
  editing.value = true
  showRecipe.value = false
  error.value = ''
}
function newOrder() {
  ingredients.value = []
  allergies.value = []
  editOrder()
}

// Which station is working, from the last line of the kitchen log.
const phase = computed(() => {
  const last = game.value?.progress.at(-1)
  if (!last || last.step === 'inspect_pantry') return 'inspector'
  if (last.step === 'cook') return last.text.includes('nutritionist') ? 'nutritionist' : 'chef'
  if (last.step === 'check_and_judge') return last.text.includes('Back to the stove') ? 'redo' : 'critic'
  return 'chef'
})
const attempt = computed(() => {
  const lines = game.value?.progress.filter(line => line.text.startsWith('The chef is cooking')) ?? []
  return Math.max(1, lines.length)
})
const redoNote = computed(() => {
  const lines = game.value?.progress.filter(line => line.text.includes('Back to the stove')) ?? []
  return lines.at(-1)?.text.replace(/^The critic scored \d+\/10: /, '').replace(/ Back to the stove\.$/, '') ?? ''
})
const PHASES = {
  inspector: { text: 'The pantry inspector is checking your fridge.', percent: 15, icon: '🧊' },
  chef: { text: 'Chef is cooking.', percent: 40, icon: '🍳' },
  nutritionist: { text: 'The nutritionist is checking the recipe.', percent: 62, icon: '🥗' },
  critic: { text: 'The critic is scoring the dish.', percent: 85, icon: '⭐' },
  redo: { text: 'Back to the stove.', percent: 30, icon: '🔁' },
}
const station = computed(() => screen.value === 'cooking' ? (phase.value === 'redo' ? 'chef' : phase.value) : '')
const lastScore = computed(() => game.value?.result?.attempts?.at(-1)?.score)

// Idle hint beside "Cook my dish".
const ordering = computed(() => screen.value === 'order' && !busy.value)
const hint = useIdleHint('kitchen-order', ordering)

const howTo = [
  'Write what is in your fridge on the order ticket, and any allergies.',
  'The pantry inspector throws out anything that is not food. Foods on your allergy list are set aside.',
  'The chef cooks, the nutritionist checks the recipe, and the critic scores it out of 10.',
  'A score of 7 or more is served. Lower, and the chef tries again, at most twice. Higher scores climb the leaderboard.',
]
const PRACTICE_STEPS = [
  'These are the ingredients on your order. Remove one with ×, or type to add more.',
  'Add an allergy if you have one. The kitchen sets those foods aside before cooking.',
  'Send the order to the chef with Cook my dish.',
]
</script>

<template>
  <div class="page fridge">
    <h1 class="sr-only">Fridge Wars</h1>

    <GameStage :scene="scene" :crop="crop" label="Fridge Wars">
      <StageLayer :box="[85, 4.3, 99, 11.8]" class="how-layer">
        <HowToPlay title="How to play Fridge Wars" :steps="howTo" practice @practice="practice = 1" />
      </StageLayer>

      <!-- Station name plates over the art; the working station glows. -->
      <template v-if="scene === SCENES.kitchen">
        <StageLayer :box="[3, 2, 27.5, 57]" only="wide" class="glow-area" :class="{ on: station === 'inspector' }" />
        <StageLayer :box="[30.6, 7.4, 44, 16.2]" only="wide" class="plate" :class="{ on: station === 'chef' }"><span>🧑‍🍳</span> Chef</StageLayer>
        <StageLayer :box="[54.2, 10, 69.6, 18.6]" only="wide" class="plate" :class="{ on: station === 'nutritionist' }"><span>🥬</span> Nutritionist</StageLayer>
        <StageLayer :box="[82, 15, 95, 24]" only="wide" class="plate" :class="{ on: station === 'critic' }"><span>⭐</span> Critic</StageLayer>
      </template>

      <!-- Practice order: never reaches the server. -->
      <StageLayer v-if="screen === 'practice'" :box="[23.3, 40, 75.8, 100]" class="ticket">
        <h2 class="ticket-title"><span class="cloche">🛎️</span> Practice order</h2>
        <template v-if="practice < 4">
          <div class="section" :class="{ spot: practice === 1 }">
            <h3>Ingredients</h3>
            <ul class="chips">
              <li v-for="item in practiceItems" :key="item" class="chip">
                <span aria-hidden="true">{{ icon(item) }}</span> {{ item }}
                <button type="button" :aria-label="`Remove ${item}`" @click="practiceItems = practiceItems.filter(entry => entry !== item)">×</button>
              </li>
            </ul>
          </div>
          <div class="section" :class="{ spot: practice === 2 }">
            <h3>Allergies <small>(optional)</small></h3>
            <div class="chips"><span class="chip toggle">🥜 peanut</span><span class="chip toggle">🥛 dairy</span></div>
          </div>
          <p class="coach" role="status">{{ PRACTICE_STEPS[practice - 1] }}</p>
          <div class="row">
            <button v-if="practice < 3" type="button" class="soft" @click="practice++">Next tip</button>
            <button type="button" class="cook" :class="{ spot: practice === 3 }" @click="practice = 4">🍲 Cook my dish</button>
          </div>
        </template>
        <template v-else>
          <p class="big-line">Order sent!</p>
          <p>In a real order the chef cooks, the nutritionist checks the recipe and the critic scores it. A score of 7 or more is served. Practice orders never count.</p>
          <button type="button" class="cook" @click="practice = 0">Return to game</button>
        </template>
      </StageLayer>

      <!-- The order ticket. -->
      <StageLayer v-else-if="screen === 'order'" :box="[23.3, 40, 75.8, 100]" class="ticket">
        <form class="ticket-form" @submit.prevent="sendOrder">
          <h2 class="ticket-title"><span class="cloche">🛎️</span> Order Ticket</h2>
          <div class="section">
            <div class="row between">
              <h3><label for="add-item">Ingredients</label></h3>
              <small>{{ ingredients.length }} of {{ MAX_ITEMS }}</small>
            </div>
            <ul class="chips">
              <li v-for="item in ingredients" :key="item" class="chip">
                <span aria-hidden="true">{{ icon(item) }}</span> {{ item }}
                <button type="button" :aria-label="`Remove ${item}`" @click="removeIngredient(item)">×</button>
              </li>
              <li class="adder">
                <input
                  id="add-item" v-model="newItem" maxlength="40" autocomplete="off"
                  :placeholder="ingredients.length ? 'Add another…' : 'What is in your fridge? e.g. rice'"
                  :disabled="ingredients.length >= MAX_ITEMS"
                  @keydown="chipKey($event, addIngredient)"
                >
                <button type="button" class="add" :disabled="!newItem.trim()" @click="addIngredient">Add</button>
              </li>
            </ul>
          </div>
          <div class="section">
            <h3><label for="add-allergy">Allergies</label> <small>(optional)</small></h3>
            <ul class="chips">
              <li v-for="item in ALLERGY_GROUPS" :key="item">
                <button type="button" class="chip toggle" :class="{ on: allergies.includes(item) }" :aria-pressed="allergies.includes(item)" @click="toggleAllergy(item)">
                  {{ icon(item) }} {{ item }}
                </button>
              </li>
              <li v-for="item in allergies.filter(entry => !ALLERGY_GROUPS.includes(entry))" :key="item" class="chip on">
                {{ item }} <button type="button" :aria-label="`Remove ${item}`" @click="removeAllergy(item)">×</button>
              </li>
              <li class="adder small">
                <input id="add-allergy" v-model="newAllergy" maxlength="40" autocomplete="off" placeholder="Other, e.g. fish" @keydown="chipKey($event, addAllergy)">
              </li>
            </ul>
          </div>
          <p v-if="error" class="error" role="alert">{{ error }}</p>
          <div class="anchor">
            <HintBubble v-if="hint.visible.value" @close="hint.dismiss">Ready? Send your order to the chef.</HintBubble>
            <button class="cook" :disabled="busy || (!ingredients.length && !newItem.trim())">🍲 {{ busy ? 'Sending…' : 'Cook my dish' }}</button>
          </div>
        </form>
      </StageLayer>

      <!-- Cooking: the ticket follows the dish. -->
      <StageLayer v-else-if="screen === 'cooking'" :box="[23.3, 40, 75.8, 100]" class="ticket" aria-live="polite">
        <div class="row between">
          <h2 class="ticket-title"><span class="cloche">🛎️</span> Order Ticket</h2>
          <span v-if="attempt > 1" class="redo-badge">🔁 Redo {{ attempt - 1 }} of 2</span>
        </div>
        <div class="status">
          <span class="status-icon" aria-hidden="true">{{ PHASES[phase].icon }}</span>
          <div class="grow">
            <p class="big-line">{{ PHASES[phase].text }}</p>
            <div class="bar" role="progressbar" :aria-valuenow="PHASES[phase].percent" aria-valuemin="0" aria-valuemax="100"><span :style="{ width: `${PHASES[phase].percent}%` }" /></div>
          </div>
        </div>
        <p v-if="redoNote && (phase === 'redo' || phase === 'chef') && attempt > 1" class="feedback">❗ {{ redoNote }}</p>
        <div>
          <h3>Your order</h3>
          <ul class="chips">
            <li v-for="item in game!.ingredients" :key="item" class="chip"><span aria-hidden="true">{{ icon(item) }}</span> {{ item }}</li>
            <li v-for="item in game!.allergies" :key="`no-${item}`" class="chip on">no {{ item }}</li>
          </ul>
        </div>
        <h3>Kitchen log</h3>
        <ol class="log">
          <li v-for="(line, index) in game!.progress.slice(-3)" :key="index">{{ line.text }}</li>
        </ol>
      </StageLayer>

      <!-- Served: the plate stays painted; the score and buttons cover the rest of the ticket. -->
      <template v-else-if="screen === 'served'">
        <StageLayer :box="[50.5, 49.5, 81.6, 79.5]" class="served-card">
          <h2 class="ticket-title"><span class="cloche">🛎️</span> Dish served!</h2>
          <p class="dish-name">{{ game!.result!.recipe!.title }}</p>
          <p class="score"><span aria-hidden="true">⭐</span> {{ game!.result!.score }}/10</p>
          <p class="small">{{ game!.result!.redos ? `After ${game!.result!.redos} ${game!.result!.redos === 1 ? 'redo' : 'redos'}.` : 'First try!' }} {{ game!.result!.reason }}</p>
        </StageLayer>
        <StageLayer :box="[16.6, 79.5, 83.2, 98]" class="served-actions">
          <button type="button" class="soft" @click="showRecipe = true">📋 View recipe</button>
          <button type="button" class="cook" @click="newOrder">🛎️ New order</button>
        </StageLayer>
      </template>

      <!-- Recipe card. -->
      <StageLayer v-else-if="screen === 'recipe'" :box="[11.5, 18.5, 87.8, 100]" class="ticket recipe">
        <h2 class="ticket-title"><span class="cloche">📋</span> Recipe</h2>
        <p class="dish-name">{{ game!.result!.recipe!.title }}</p>
        <div class="recipe-grid">
          <div>
            <h3>Ingredients</h3>
            <ul class="stack">
              <li v-for="item in game!.result!.recipe!.ingredients" :key="item" class="chip"><span aria-hidden="true">{{ icon(item.split(' ').at(-1)!) }}</span> {{ item }}</li>
            </ul>
          </div>
          <div>
            <h3>Preparation</h3>
            <ol class="steps">
              <li v-for="step in game!.result!.recipe!.steps" :key="step">{{ step }}</li>
            </ol>
            <p v-if="game!.result!.nutrition" class="small">🥬 {{ game!.result!.nutrition }}</p>
          </div>
        </div>
        <div class="row center">
          <button type="button" class="soft" @click="showRecipe = false">← Back</button>
        </div>
      </StageLayer>

      <!-- Refused or failed: the order is kept so it can be changed or sent again. -->
      <StageLayer v-else :box="[23.3, 40, 75.8, 100]" class="ticket">
        <div class="alert">
          <h2>✖ {{ screen === 'refused' ? 'Dish refused!' : 'The kitchen couldn’t finish this order.' }}</h2>
          <p>{{ game!.result?.reason }}</p>
          <p v-if="screen === 'refused' && game!.result?.attempts?.length" class="pill">
            🔁 Redos: {{ game!.result!.attempts!.length - 1 }}/2<template v-if="lastScore !== undefined"> · last score {{ lastScore }}/10</template>
          </p>
        </div>
        <ul class="chips">
          <li v-for="item in game!.ingredients" :key="item" class="chip"><span aria-hidden="true">{{ icon(item) }}</span> {{ item }}</li>
        </ul>
        <p v-if="error" class="error" role="alert">{{ error }}</p>
        <div class="row">
          <button v-if="game!.result?.recipe" type="button" class="soft" @click="showRecipe = true">📋 Last recipe</button>
          <button type="button" class="soft" @click="editOrder">✏️ Edit order</button>
          <button v-if="screen === 'failed'" type="button" class="cook" :disabled="busy" @click="sendOrder">🔁 Try again</button>
        </div>
      </StageLayer>
    </GameStage>

    <section class="panel ranks">
      <h2>Leaderboard</h2>
      <LeaderBoard game="kitchen" :refresh-key="['served', 'refused', 'failed'].includes(status) ? game?.id : undefined" />
    </section>
  </div>
</template>

<style scoped>
.fridge {
  --cream: #faf0e0;
  --cream-deep: #f3e2c8;
  --cocoa: #3d2418;
  --orange: #fc5d0c;
  --orange-deep: #c94207;
  --crease: #e6cfae;
  --stage-ground: #f6e3c8;
  --how-bg: #fff6ea;
  --how-edge: #f0c9a0;
  --how-ink: #3d2418;
  --how-action: #fc5d0c;
  --how-font: 'Fredoka Variable', system-ui, sans-serif;
  --bubble-bg: #fff7ea;
  --bubble-edge: #ffb347;
  --bubble-ink: #3d2418;
}
.fridge :deep(.layer) { font-family: 'Fredoka Variable', system-ui, sans-serif; color: var(--cocoa); }
.how-layer { z-index: 3; }

/* The ticket */
.ticket {
  display: flex;
  flex-direction: column;
  gap: .5em;
  padding: 1.2em 2.2em .9em;
  background: linear-gradient(var(--cream), #fbecd7);
  border-radius: .3em .3em 0 0;
  box-shadow: 0 -.2em 1.2em #0003, inset 0 0 0 .15em #fff8;
  overflow: auto;
  -webkit-mask: radial-gradient(.5em at 50% 0, #0000 98%, #000) 0 0 / 1.4em 100% repeat-x;
          mask: radial-gradient(.5em at 50% 0, #0000 98%, #000) 0 0 / 1.4em 100% repeat-x;
}
.ticket-form { display: flex; flex-direction: column; gap: .45em; height: 100%; }
.ticket-title { display: flex; align-items: center; justify-content: center; gap: .4em; font-size: 1.8em; font-weight: 700; margin: 0; }
.ticket-title::after { content: none; }
.cloche { font-size: .9em; }
h3 { font-size: 1.2em; font-weight: 700; margin: 0 0 .25em; color: var(--cocoa); }
h3 small, .row small { font-weight: 500; font-size: .8em; color: #7a5a44; }
p { margin: 0; max-width: none; }
.section { padding: .15em .3em; border-radius: .8em; }
.spot { outline: .25em solid #ffb347; outline-offset: .2em; box-shadow: 0 0 0 .6em #ffb34733; }
.row { display: flex; align-items: center; gap: .7em; flex-wrap: wrap; }
.row.between { justify-content: space-between; }
.row.center { justify-content: center; }
.grow { flex: 1; min-width: 0; }
.anchor { position: relative; margin-top: auto; }
.error { color: #b3261e; font-weight: 600; }
.small { font-size: .9em; color: #6b4a36; }
.big-line { font-size: 1.5em; font-weight: 700; }

/* Chips */
.chips { list-style: none; padding: 0; margin: 0; display: flex; flex-wrap: wrap; gap: .5em; align-items: center; }
.chip {
  display: inline-flex;
  align-items: center;
  gap: .35em;
  padding: .35em .7em;
  border: .12em solid var(--crease);
  border-radius: 999px;
  background: #fffaf2;
  font-size: 1em;
  font-weight: 600;
  color: var(--cocoa);
  box-shadow: 0 .12em .3em #0001;
  text-transform: capitalize;
}
.chip button {
  display: grid;
  place-items: center;
  width: 1.3em;
  height: 1.3em;
  padding: 0;
  border: 0;
  border-radius: 50%;
  background: #cdbba6;
  color: #fff;
  font-size: .85em;
  line-height: 1;
  cursor: pointer;
}
.chip.toggle { cursor: pointer; font-family: inherit; }
.chip.toggle.on, .chip.on { background: #ffe3cc; border-color: var(--orange); color: #8a2c00; }
.adder { display: flex; gap: .4em; flex: 1 1 9em; }
.adder.small { flex: 1 1 8em; }
.adder input {
  flex: 1;
  min-width: 0;
  padding: .45em .8em;
  border: .12em dashed #d9bd98;
  border-radius: 999px;
  background: #fffdf8;
  color: var(--cocoa);
  font: inherit;
  font-size: 1.05em;
}
.adder input:focus { outline: none; border-style: solid; border-color: var(--orange); }
.add { padding: 0 .9em; border: 0; border-radius: 999px; background: #ffe3cc; color: #8a2c00; font: inherit; font-weight: 600; cursor: pointer; }
.add:disabled { opacity: .5; cursor: not-allowed; }

/* Buttons */
button { font: inherit; }
.cook {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: .4em;
  width: 100%;
  min-height: 2.1em;
  padding: .2em 1.2em;
  border: 0;
  border-radius: 999px;
  background: linear-gradient(#ff7a2e, var(--orange));
  color: #fff;
  font-size: 1.6em;
  font-weight: 700;
  box-shadow: 0 .18em 0 var(--orange-deep), 0 .4em .8em #c9420755;
  cursor: pointer;
  transition: transform .08s, filter .08s;
}
.row .cook { width: auto; flex: 1; }
.soft {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: .4em;
  min-height: 2.6em;
  padding: .3em 1.3em;
  border: .14em solid var(--crease);
  border-radius: 999px;
  background: #fffaf2;
  color: var(--cocoa);
  font-size: 1.25em;
  font-weight: 600;
  cursor: pointer;
  box-shadow: 0 .14em 0 #d8bd99;
}
.cook:hover:not(:disabled), .soft:hover:not(:disabled) { filter: brightness(1.05); }
.cook:active:not(:disabled), .soft:active:not(:disabled) { transform: translateY(.1em); }
.cook:disabled, .soft:disabled { opacity: .55; cursor: not-allowed; }

/* Station plates */
.plate {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: .35em;
  border: .18em solid #e7a76b;
  border-radius: 999px;
  background: linear-gradient(#fffaf0, #fbe8cf);
  font-size: 1.55em;
  font-weight: 700;
  box-shadow: 0 .15em .4em #0003;
  transition: box-shadow .3s, transform .3s;
}
.plate.on { border-color: #ff9a3d; box-shadow: 0 0 0 .2em #ffcf7a, 0 0 1.2em .3em #ffb347; transform: scale(1.05); animation: pulse 1.2s ease-in-out infinite; }
.glow-area { border-radius: 1.5em; transition: box-shadow .3s; pointer-events: none; }
.glow-area.on { box-shadow: inset 0 0 0 .25em #ffcf7a, 0 0 2em .4em #ffb34799; animation: pulse 1.2s ease-in-out infinite; }
@keyframes pulse { 50% { filter: brightness(1.15); } }

/* Cooking */
.status {
  display: flex;
  align-items: center;
  gap: .9em;
  padding: .8em 1.1em;
  border: .15em solid #f2c79c;
  border-radius: 1em;
  background: #fff8ee;
  box-shadow: 0 0 0 .3em #ffe7c766;
}
.status-icon { font-size: 2.6em; }
.bar { height: .9em; margin-top: .45em; border-radius: 999px; background: #eadbc6; overflow: hidden; }
.bar span { display: block; height: 100%; border-radius: inherit; background: linear-gradient(90deg, #ff9a3d, var(--orange)); transition: width .6s ease; }
.redo-badge, .pill { display: inline-flex; gap: .3em; align-items: center; padding: .3em .9em; border-radius: 999px; background: #e9483b; color: #fff; font-weight: 700; font-size: 1.1em; }
.pill { background: #fde2dc; color: #9b2b1f; margin-top: .4em; }
.feedback { padding: .6em 1em; border-radius: .8em; background: #fde2dc; color: #7a2015; font-weight: 600; font-size: 1.15em; }
.log { margin: 0; padding-left: 1.3em; font-size: .95em; color: #6b4a36; }

/* Served */
.served-card {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: .35em;
  text-align: center;
  background: #fae5ca;
  border-radius: 1em;
}
.served-card .ticket-title { font-size: 1.8em; }
.dish-name { font-size: 1.35em; font-weight: 600; text-align: center; }
.score {
  display: inline-flex;
  align-items: center;
  gap: .3em;
  padding: .1em .8em;
  border-radius: 999px;
  background: #fff1a8;
  box-shadow: 0 .15em .4em #c9a00033;
  font-size: 2.6em;
  font-weight: 700;
}
.served-actions { display: flex; align-items: center; justify-content: space-between; gap: 2em; padding: 0 1.5em; background: #fae5ca; }
.served-actions .soft { flex: 1; font-size: 1.5em; }
.served-actions .cook { flex: 1.3; width: auto; font-size: 1.6em; }

/* Recipe */
.recipe { padding: 1.6em 3em 1.2em; font-size: 1.15em; }
.recipe .chip { font-size: 1.1em; }
.recipe-grid { display: grid; grid-template-columns: minmax(10em, 1fr) 2fr; gap: 1.5em; flex: 1; min-height: 0; }
.recipe-grid > div + div { padding-left: 1.5em; border-left: .1em solid var(--crease); }
.stack { list-style: none; padding: 0; margin: 0; display: grid; gap: .45em; justify-items: start; }
.steps { margin: 0 0 .7em; padding: 0; list-style: none; counter-reset: step; display: grid; gap: .55em; font-size: 1.1em; }
.steps li { counter-increment: step; display: flex; gap: .6em; align-items: baseline; }
.steps li::before {
  content: counter(step);
  display: grid;
  place-items: center;
  flex: none;
  width: 1.6em;
  height: 1.6em;
  border-radius: 50%;
  background: #f5a623;
  color: #fff;
  font-weight: 700;
  font-size: .9em;
}

/* Refused */
.alert { padding: .9em 1.2em; border: .15em solid #f4b4a8; border-radius: 1em; background: #fff1ee; }
.alert h2 { font-size: 1.6em; color: #b3261e; margin: 0 0 .2em; }

.coach { padding: .6em 1em; border-radius: .8em; background: #fff1d6; font-weight: 600; }

.ranks { margin-top: 1.5rem; }

@container stage (max-width: 700px) {
  .ticket, .recipe { padding: 1.2em 1em 1em; border-radius: 1em; -webkit-mask: none; mask: none; }
  .ticket-title { font-size: 1.5em; }
  .cook { font-size: 1.3em; }
  .served-card { padding: 1em; }
  .served-actions { flex-direction: column; gap: .6em; padding: 1em; border-radius: 1em; }
  .served-actions .soft, .served-actions .cook { width: 100%; font-size: 1.15em; }
  .recipe-grid { grid-template-columns: 1fr; }
  .recipe-grid > div + div { padding-left: 0; border-left: 0; }
}
</style>
