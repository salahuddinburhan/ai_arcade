<script setup lang="ts">
definePageMeta({ layout: 'bare' })

const form = reactive({ token: '', password: '' })
const done = ref(false)
const { busy, error, run } = useAction()

function submit() {
  run(async () => {
    await api('auth/reset', { token: form.token.trim(), password: form.password })
    done.value = true
  })
}
</script>

<template>
  <section class="panel small">
    <h1>New password</h1>
    <template v-if="done">
      <p class="notice ok" role="status">Your password is reset. Every device was signed out.</p>
      <NuxtLink to="/login" class="button">Sign in</NuxtLink>
    </template>
    <form v-else @submit.prevent="submit">
      <label class="field">Code from the email
        <input v-model="form.token" autocomplete="one-time-code" maxlength="128" required>
      </label>
      <label class="field">New password
        <input v-model="form.password" type="password" autocomplete="new-password" minlength="10" maxlength="256" required>
        <span class="hint">10 to 256 characters, not your email or username.</span>
      </label>
      <p class="notice error" role="alert">{{ error }}</p>
      <button class="button" :disabled="busy">Set new password</button>
    </form>
  </section>
</template>

<style scoped>
.small { width: min(26rem, 100%); }
form { display: grid; gap: .9rem; }
</style>
