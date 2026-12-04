export type GameKey = 'mystery' | 'kitchen' | 'quiz'

export interface GameInfo {
  key: GameKey
  name: string
  genre: string
  pitch: string
  rules: string
  cast: string
  color: string
}

export const GAMES: GameInfo[] = [
  {
    key: 'mystery',
    name: 'Midnight Mansion',
    genre: 'Detective',
    pitch: 'The clockmaker is dead. Five suspects, one night, twelve questions.',
    rules: 'Question suspects, search rooms and read the case files. Accuse the killer with the right weapon to solve the case.',
    cast: 'Suspects played by AI',
    color: 'var(--mansion)',
  },
  {
    key: 'kitchen',
    name: 'Fridge Wars',
    genre: 'Cooking show',
    pitch: 'Empty your fridge. An AI kitchen crew cooks, and a critic scores the dish.',
    rules: 'List your leftovers and allergies. A dish needs 7 out of 10 from the critic to be served, and the chef gets two redos.',
    cast: 'Chef, nutritionist and critic played by AI',
    color: 'var(--fridge)',
  },
  {
    key: 'quiz',
    name: 'Quiz Showdown',
    genre: 'Quiz show',
    pitch: 'Five questions, thirty seconds each, three AI rivals on the buzzers.',
    rules: 'Pick a topic and beat the rookie, the professor and the joker. Each right answer scores 10 points.',
    cast: 'Host and rivals played by AI',
    color: 'var(--quiz)',
  },
]

export const gameInfo = (key: string) => GAMES.find(game => game.key === key)
