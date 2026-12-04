<script setup lang="ts">
definePageMeta({ layout: 'bare' })

const email = ref('')
const sent = ref('')
const { busy, error, run } = useAction()

function submit() {
  run(async () => {
    const reply = await api<{ message: string }>('auth/forgot', { email: email.value })
    sent.value = reply.message
  })
}
</script>

<template>
  <section class="panel small">
    <h1>Reset password</h1>
    <p>Enter your account email. We send a one-time code that works for 30 minutes.</p>
    <form @submit.prevent="submit">
      <label class="field">Email
        <input v-model="email" type="email" autocomplete="email" maxlength="254" required>
      </label>
      <p v-if="sent" class="notice ok" role="status">{{ sent }}</p>
      <p v-else class="notice error" role="alert">{{ error }}</p>
      <button class="button" :disabled="busy">Send the code</button>
    </form>
    <p class="links"><NuxtLink to="/reset">I have a code</NuxtLink> <NuxtLink to="/login">Back to sign in</NuxtLink></p>
  </section>
</template>

<style scoped>
.small { width: min(26rem, 100%); }
form { display: grid; gap: .9rem; }
.links { display: flex; gap: 1.5rem; margin: 1rem 0 0; }
</style>
