<template>
  <main class="bare">
    <slot />
  </main>
</template>

<style scoped>
.bare { min-height: 100vh; display: grid; place-items: center; padding: 2rem 1rem; }
</style>
