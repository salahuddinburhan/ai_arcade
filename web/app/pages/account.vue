<script setup lang="ts">
const player = usePlayer()
const rename = reactive({ username: '', current_password: '' })
const password = reactive({ current_password: '', new_password: '', new_password_again: '' })
const removal = reactive({ password: '', sure: false })
const message = ref('')

const renaming = useAction()
const changing = useAction()
const deleting = useAction()

function changeUsername() {
  message.value = ''
  renaming.run(async () => {
    player.value = await api<Player>('account/username', { ...rename })
    message.value = `Your username is now ${player.value.username}.`
    Object.assign(rename, { username: '', current_password: '' })
  })
}

function changePassword() {
  message.value = ''
  changing.run(async () => {
    await api('account/password', { ...password })
    message.value = 'Your password is changed. Other devices are signed out.'
    Object.assign(password, { current_password: '', new_password: '', new_password_again: '' })
  })
}

function deleteAccount() {
  deleting.run(async () => {
    await api('account/delete', { password: removal.password })
    for (const key of Object.keys(localStorage)) {
      if (key.endsWith(`:${player.value?.game_id}`)) localStorage.removeItem(key)
    }
    player.value = null
    await navigateTo('/login')
  })
}
</script>

<template>
  <div class="page narrow">
    <h1>Account</h1>
    <p>Signed in as <strong>{{ player?.username }}</strong>, Game ID {{ player?.game_id }}.</p>
    <p class="notice ok" role="status">{{ message }}</p>

    <section class="panel">
      <h2>Change username</h2>
      <form @submit.prevent="changeUsername">
        <label class="field">New username
          <input v-model="rename.username" autocomplete="username" minlength="3" maxlength="20" pattern="[A-Za-z0-9_]+" required>
        </label>
        <label class="field">Current password
          <input v-model="rename.current_password" type="password" autocomplete="current-password" maxlength="256" required>
        </label>
        <p class="notice error" role="alert">{{ renaming.error.value }}</p>
        <button class="button" :disabled="renaming.busy.value">Change username</button>
      </form>
    </section>

    <section class="panel">
      <h2>Change password</h2>
      <form @submit.prevent="changePassword">
        <label class="field">Current password
          <input v-model="password.current_password" type="password" autocomplete="current-password" maxlength="256" required>
        </label>
        <label class="field">New password
          <input v-model="password.new_password" type="password" autocomplete="new-password" minlength="10" maxlength="256" required>
          <span class="hint">10 to 256 characters, not your email or username. Other devices are signed out.</span>
        </label>
        <label class="field">Type the new password again
          <input v-model="password.new_password_again" type="password" autocomplete="new-password" minlength="10" maxlength="256" required>
        </label>
        <p class="notice error" role="alert">{{ changing.error.value }}</p>
        <button class="button" :disabled="changing.busy.value">Change password</button>
      </form>
    </section>

    <section class="panel">
      <h2>Sessions</h2>
      <p>Sign out on this device and every other device where you are signed in.</p>
      <button class="button quiet" type="button" @click="signOut(true)">Sign out everywhere</button>
    </section>

    <section class="panel danger-zone">
      <h2>Delete account</h2>
      <p>This deletes your account, your games in all three games and your leaderboard places. It cannot be undone.</p>
      <form @submit.prevent="deleteAccount">
        <label class="field">Password
          <input v-model="removal.password" type="password" autocomplete="current-password" maxlength="256" required>
        </label>
        <label class="check"><input v-model="removal.sure" type="checkbox" required> I understand this cannot be undone</label>
        <p class="notice error" role="alert">{{ deleting.error.value }}</p>
        <button class="button danger" :disabled="deleting.busy.value || !removal.sure">Delete my account</button>
      </form>
    </section>
  </div>
</template>

<style scoped>
.narrow { width: min(40rem, 100% - 2rem); }
.panel { margin-bottom: 1.5rem; }
form { display: grid; gap: .9rem; justify-items: start; }
form .field { width: 100%; }
.check { display: flex; gap: .5rem; align-items: center; font-weight: 700; }
.danger-zone { border-color: var(--bad); }
</style>
