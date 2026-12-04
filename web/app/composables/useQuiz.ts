export type Contestant = 'you' | 'rookie' | 'professor' | 'joker'

export interface QuizRound {
  number: number
  skipped: boolean
  question?: string
  options?: string[]
  correct?: number
  picks?: Record<Contestant, number | null>
  reasons?: Partial<Record<Contestant, string>>
  points?: Record<Contestant, number>
  late?: boolean
}

export interface QuizShow {
  id: string
  status: 'choosing_topic' | 'playing' | 'finished'
  topic: string | null
  rounds_total: number
  // A waiting round has been written but not started: only its number is sent, and its
  // clock starts when the player sends "next".
  current: null | {
    number: number
    waiting: boolean
    seconds_left: number
    question?: string
    options?: string[]
    host?: string
    fact_check?: string
  }
  history: QuizRound[]
  scores: Record<Contestant, number>
  result: null | { winners: Contestant[]; you_won: boolean }
}

export const CONTESTANTS: Record<Contestant, string> = {
  you: 'You', rookie: 'Rookie', professor: 'Professor', joker: 'Joker',
}

const BASE = 'games/quiz/games'

export function useQuiz() {
  const show = ref<QuizShow>()
  const secondsLeft = ref(0)
  const action = useAction()
  const savedKey = () => `quiz-show:${usePlayer().value?.game_id}`
  let ticker: ReturnType<typeof setInterval> | undefined

  function display(next: QuizShow) {
    show.value = next
    localStorage.setItem(savedKey(), next.id)
    clearInterval(ticker)
    if (next.current && !next.current.waiting) {
      const deadline = Date.now() + next.current.seconds_left * 1000
      const round = next.current.number
      const tick = () => {
        secondsLeft.value = Math.max(0, Math.ceil((deadline - Date.now()) / 1000))
        if (secondsLeft.value === 0) {
          clearInterval(ticker)
          if (show.value?.current?.number === round) answer(null)
        }
      }
      tick()
      ticker = setInterval(tick, 250)
    }
  }

  async function resume() {
    const id = localStorage.getItem(savedKey())
    if (!id) return
    try {
      display(await api<QuizShow>(`${BASE}/${id}`))
    } catch (error: any) {
      if (error.status === 404) localStorage.removeItem(savedKey())
    }
  }

  const start = () => action.run(async () => display(await api<QuizShow>(BASE, {})))
  const chooseTopic = (topic: string) => action.run(async () => {
    display(await api<QuizShow>(`${BASE}/${show.value!.id}/action`, { action: 'topic', topic }))
  })

  const startRound = () => action.run(async () => {
    display(await api<QuizShow>(`${BASE}/${show.value!.id}/action`, { action: 'next', round: show.value!.current!.number }))
  })

  function answer(choice: number | null) {
    const current = show.value?.current
    if (!current || current.waiting) return
    return action.run(async () => {
      display(await api<QuizShow>(`${BASE}/${show.value!.id}/action`, { action: 'answer', round: current.number, choice }))
    })
  }

  onBeforeUnmount(() => clearInterval(ticker))

  return { show, secondsLeft, ...action, resume, start, chooseTopic, answer, startRound }
}
