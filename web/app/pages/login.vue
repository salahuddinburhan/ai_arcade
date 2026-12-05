<script setup lang="ts">
definePageMeta({ layout: 'bare' })

const mode = ref<'sign-in' | 'register'>('sign-in')
const form = reactive({ email: '', username: '', password: '', password_again: '' })
const { busy, error, run } = useAction()
const route = useRoute()
const resetEnabled = useResetEnabled()

const passwordRules = computed(() => {
  const value = form.password
  return [
    { text: '10 to 256 characters', ok: value.length >= 10 && value.length <= 256 },
    { text: 'Not your email or username', ok: !!value && value.toLowerCase() !== form.email.trim().toLowerCase() && value.toLowerCase() !== form.username.trim().toLowerCase() },
    { text: 'Both passwords match', ok: !!value && value === form.password_again },
  ]
})

function submit() {
  run(async () => {
    if (mode.value === 'register') {
      await api('auth/register', { ...form })
    }
    usePlayer().value = await api<Player>('auth/login', { email: form.email, password: form.password })
    const next = typeof route.query.next === 'string' && route.query.next.startsWith('/') ? route.query.next : '/'
    await navigateTo(next)
  })
}
</script>

<template>
  <div class="door">
    <div class="marquee" aria-hidden="true">
      <div v-for="game in GAMES" :key="game.key" class="peek"><GameArt :game="game.key" /></div>
    </div>
    <section class="panel sign-in">
      <h1>AI Arcade</h1>
      <p>Three games where the other players are AI. Sign in to pick one.</p>
      <div class="switch" role="tablist" aria-label="Account">
        <button type="button" role="tab" :aria-selected="mode === 'sign-in'" @click="mode = 'sign-in'">Sign in</button>
        <button type="button" role="tab" :aria-selected="mode === 'register'" @click="mode = 'register'">Create account</button>
      </div>
      <form @submit.prevent="submit">
        <label class="field">Email
          <input v-model="form.email" type="email" autocomplete="email" maxlength="254" required>
        </label>
        <label v-if="mode === 'register'" class="field">Username
          <input v-model="form.username" autocomplete="username" minlength="3" maxlength="20" pattern="[A-Za-z0-9_]+" required>
          <span class="hint">3 to 20 letters, numbers or underscores. Shown on the leaderboards.</span>
        </label>
        <label class="field">Password
          <input v-model="form.password" type="password" :autocomplete="mode === 'register' ? 'new-password' : 'current-password'" maxlength="256" required>
        </label>
        <template v-if="mode === 'register'">
          <label class="field">Type the password again
            <input v-model="form.password_again" type="password" autocomplete="new-password" maxlength="256" required>
          </label>
          <ul class="rules" aria-label="Password rules">
            <li v-for="rule in passwordRules" :key="rule.text" :class="{ ok: rule.ok }">
              <span aria-hidden="true">{{ rule.ok ? '✓' : '○' }}</span> {{ rule.text }}<span class="sr-only">{{ rule.ok ? ', met' : ', not met yet' }}</span>
            </li>
          </ul>
        </template>
        <p class="notice error" role="alert">{{ error }}</p>
        <button class="button" :disabled="busy">{{ mode === 'register' ? 'Create account and play' : 'Sign in' }}</button>
      </form>
      <p v-if="resetEnabled" class="forgot"><NuxtLink to="/forgot">Forgot your password?</NuxtLink></p>
      <p v-else class="forgot">Password reset is off. Add an email account in the AI Arcade launcher's settings to turn it on.</p>
    </section>
  </div>
</template>

<style scoped>
.door { width: min(60rem, 100%); display: grid; grid-template-columns: 1fr minmax(18rem, 25rem); gap: 2rem; align-items: center; }
.marquee { display: grid; gap: 1rem; width: min(100%, 26rem); justify-self: center; transform: rotate(-4deg); }
.peek { aspect-ratio: 16 / 9; border-radius: var(--radius); overflow: hidden; border: 3px solid #0006; box-shadow: 8px 8px 0 #0005; }
.peek:nth-child(2) { margin-left: 3rem; }
.sign-in h1 { color: var(--marquee); text-shadow: 3px 3px 0 #0008; }
.switch { display: flex; gap: .25rem; margin-bottom: 1rem; padding: .25rem; border-radius: 12px; background: var(--panel-deep); }
.switch button { flex: 1; padding: .45em; border: 0; border-radius: 9px; background: transparent; font-weight: 800; cursor: pointer; }
.switch button[aria-selected="true"] { background: var(--marquee); color: #2a1c00; }
form { display: grid; gap: .9rem; }
form .button { justify-self: start; }
.rules { list-style: none; margin: 0; padding: 0; color: var(--muted); font-size: .9rem; }
.rules .ok { color: var(--good); }
.forgot { margin: 1rem 0 0; }
@media (max-width: 760px) {
  .door { grid-template-columns: 1fr; }
  .marquee { display: none; }
}
</style>
