export interface MysteryCase {
  id: string
  status: 'playing' | 'won' | 'lost'
  title: string
  questions_left: number
  questions_used: number
  clues: { id: string; text: string }[]
  searched: string[]
  history: { speaker: string; text: string }[]
  pending_accusation: { suspect: string; weapon: string } | null
  suspects: { id: string; name: string; role: string }[]
  rooms: { id: string; name: string }[]
  weapons: { id: string; name: string }[]
}

const BASE = 'games/mystery/games'

export function useMystery() {
  const game = ref<MysteryCase>()
  const action = useAction()
  const savedKey = () => `mystery-case:${usePlayer().value?.game_id}`

  function show(next: MysteryCase) {
    game.value = next
    localStorage.setItem(savedKey(), next.id)
  }

  async function resume() {
    const id = localStorage.getItem(savedKey())
    if (!id) return
    try {
      show(await api<MysteryCase>(`${BASE}/${id}`))
    } catch (error: any) {
      if (error.status === 404) localStorage.removeItem(savedKey())
    }
  }

  const start = () => action.run(async () => show(await api<MysteryCase>(BASE, {})))
  const move = (body: object) => action.run(async () => show(await api<MysteryCase>(`${BASE}/${game.value!.id}/action`, body)))

  return { game, ...action, resume, start, move }
}
