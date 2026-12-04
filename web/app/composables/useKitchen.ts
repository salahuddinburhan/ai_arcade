export interface Recipe {
  title: string
  ingredients: string[]
  steps: string[]
}

export interface KitchenGame {
  id: string
  status: 'ready' | 'cooking' | 'served' | 'refused' | 'failed'
  ingredients: string[]
  allergies: string[]
  progress: { step: string; text: string }[]
  result: null | {
    reason: string
    recipe?: Recipe
    score?: number
    redos?: number
    nutrition?: string
    attempts?: { attempt: number; score: number; reason: string }[]
  }
}

const BASE = 'games/kitchen/games'

export function useKitchen() {
  const game = ref<KitchenGame>()
  const action = useAction()
  const savedKey = () => `kitchen-game:${usePlayer().value?.game_id}`
  let timer: ReturnType<typeof setTimeout> | undefined

  function show(next: KitchenGame) {
    game.value = next
    localStorage.setItem(savedKey(), next.id)
    clearTimeout(timer)
    if (next.status === 'cooking') {
      timer = setTimeout(() => {
        api<KitchenGame>(`${BASE}/${next.id}`).then(show).catch((error) => {
          action.error.value = error.message
        })
      }, 1000)
    }
  }

  async function resume() {
    const id = localStorage.getItem(savedKey())
    if (!id) return
    try {
      show(await api<KitchenGame>(`${BASE}/${id}`))
    } catch (error: any) {
      if (error.status === 404) localStorage.removeItem(savedKey())
    }
  }

  // Each order is a new game: one game cooks one dish.
  const cook = (ingredients: string[], allergies: string[]) => action.run(async () => {
    const fresh = await api<KitchenGame>(BASE, {})
    show(await api<KitchenGame>(`${BASE}/${fresh.id}/action`, { action: 'cook', ingredients, allergies }))
  })

  onBeforeUnmount(() => clearTimeout(timer))

  return { game, ...action, resume, cook }
}
