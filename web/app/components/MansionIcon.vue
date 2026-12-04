<script setup lang="ts">
// Small line icons for Midnight Mansion, drawn in currentColor.
defineProps<{ name: string }>()
</script>

<template>
  <svg class="icon" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
    <template v-if="name === 'notebook'">
      <path d="M5 3h12a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5z" fill="#7a3b26" stroke="#4a2114" />
      <path d="M8 3v18" stroke="#4a2114" /><rect x="10.5" y="6.5" width="6" height="3" rx=".5" fill="#e8b860" stroke="none" />
    </template>
    <template v-else-if="name === 'search'"><circle cx="10.5" cy="10.5" r="6" /><path d="m15 15 5 5" /></template>
    <template v-else-if="name === 'back'"><path d="M19 12H5m6-6-6 6 6 6" /></template>
    <template v-else-if="name === 'home'"><path d="M4 11 12 4l8 7v9h-5v-6H9v6H4z" /></template>
    <template v-else-if="name === 'pencil'"><path d="M4 20h4L19 9l-4-4L4 16z" /><path d="m13.5 6.5 4 4" /></template>
    <template v-else-if="name === 'gavel'"><path d="m13 4 7 7m-9-5 6 6m-9.5 3.5L14 9m-9 9 3 3m-5 0h9" /></template>
    <template v-else-if="name === 'scales'"><path d="M12 4v16m-6 0h12M5 8h14M7 8l-3 6a3 3 0 0 0 6 0zm10 0-3 6a3 3 0 0 0 6 0z" /></template>
    <template v-else-if="name === 'check'"><path d="m5 12.5 4.5 4.5L19 7" /></template>
    <template v-else-if="name === 'cross'"><path d="M6 6l12 12M18 6 6 18" /></template>
    <template v-else-if="name === 'folder'"><path d="M3 6h6l2 2h10v11H3z" /><path d="m10 11 4 4m0-4-4 4" /></template>
    <template v-else-if="name === 'files'"><path d="M6 3h9l4 4v14H6z" /><path d="M15 3v4h4M9 12h7m-7 4h7" /></template>
    <template v-else-if="name === 'chat'"><path d="M4 5h16v11H9l-5 4z" /></template>
    <template v-else-if="name === 'key'"><circle cx="7.5" cy="12" r="3.5" /><path d="M11 12h10m-3 0v3m-3-3v2" /></template>
    <template v-else-if="name === 'shears'"><circle cx="6" cy="17" r="2.5" /><circle cx="14" cy="18" r="2.5" /><path d="M7.5 15 20 4M12.6 16 9 4" /></template>
    <template v-else-if="name === 'stone'"><path d="M5 17 8 8l7-3 4 6-2 7-8 1z" /><path d="m8 8 4 4 7-1M12 12l-3 7" /></template>
    <template v-else-if="name === 'study'"><path d="M3 20V9h18v11M3 13h18M8 9V5h8v4" /></template>
    <template v-else-if="name === 'workshop'"><circle cx="12" cy="12" r="3" /><path d="M12 3v3m0 12v3M3 12h3m12 0h3M5.6 5.6l2.1 2.1m8.6 8.6 2.1 2.1m0-12.8-2.1 2.1m-8.6 8.6-2.1 2.1" /></template>
    <template v-else-if="name === 'gallery'"><rect x="4" y="4" width="16" height="16" rx="1" /><path d="m4 16 5-5 4 4 2-2 5 5" /><circle cx="15.5" cy="8.5" r="1.5" /></template>
    <template v-else-if="name === 'greenhouse'"><path d="M12 20V10m0 0c0-4 3-6 7-6 0 4-3 6-7 6zm0 3c0-3-2-5-6-5 0 3 2 5 6 5z" /></template>
    <template v-else><circle cx="12" cy="12" r="8" /></template>
  </svg>
</template>

<style scoped>
.icon { width: 1.25em; height: 1.25em; flex: none; vertical-align: -.25em; }
</style>
