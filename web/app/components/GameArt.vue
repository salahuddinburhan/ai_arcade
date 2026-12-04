<script setup lang="ts">
defineProps<{ game: GameKey }>()
</script>

<template>
  <svg viewBox="0 0 320 180" role="img" class="art" preserveAspectRatio="xMidYMid slice">
    <template v-if="game === 'mystery'">
      <title>A mansion with a clock tower under a full moon</title>
      <defs>
        <linearGradient id="mansion-sky" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stop-color="#2a1458" />
          <stop offset="1" stop-color="#6b3fbf" />
        </linearGradient>
      </defs>
      <rect width="320" height="180" fill="url(#mansion-sky)" />
      <circle cx="252" cy="46" r="26" fill="#fff4c2" />
      <circle cx="262" cy="40" r="22" fill="#2f1862" opacity=".22" />
      <g fill="#fff" opacity=".7">
        <circle cx="40" cy="30" r="1.5" /><circle cx="96" cy="18" r="1" /><circle cx="180" cy="26" r="1.2" />
        <circle cx="300" cy="96" r="1" /><circle cx="20" cy="80" r="1" /><circle cx="210" cy="64" r="1" />
      </g>
      <path d="M0 150 Q80 134 160 146 T320 140 V180 H0Z" fill="#160a33" />
      <g fill="#1d0e3f">
        <rect x="62" y="88" width="160" height="66" />
        <path d="M54 90 L142 52 L230 90Z" />
        <rect x="126" y="28" width="32" height="70" />
        <path d="M120 30 L142 6 L164 30Z" />
        <rect x="76" y="70" width="12" height="22" />
      </g>
      <circle cx="142" cy="48" r="10" fill="#fff4c2" />
      <path d="M142 48 V41 M142 48 L147 50" stroke="#1d0e3f" stroke-width="2" stroke-linecap="round" />
      <g fill="#ffc83d">
        <rect x="80" y="104" width="12" height="16" /><rect x="108" y="104" width="12" height="16" />
        <rect x="164" y="104" width="12" height="16" opacity=".35" /><rect x="192" y="104" width="12" height="16" />
        <rect x="134" y="122" width="16" height="32" rx="8" opacity=".85" />
      </g>
    </template>

    <template v-else-if="game === 'kitchen'">
      <title>An open fridge full of food next to a steaming pot</title>
      <rect width="320" height="180" fill="#e9472f" />
      <g fill="#ff6a52">
        <rect x="0" y="0" width="40" height="40" /><rect x="80" y="0" width="40" height="40" />
        <rect x="160" y="0" width="40" height="40" /><rect x="240" y="0" width="40" height="40" />
        <rect x="40" y="40" width="40" height="40" /><rect x="120" y="40" width="40" height="40" />
        <rect x="200" y="40" width="40" height="40" /><rect x="280" y="40" width="40" height="40" />
      </g>
      <rect x="0" y="150" width="320" height="30" fill="#7a2216" />
      <rect x="60" y="22" width="96" height="132" rx="10" fill="#f6f7fb" />
      <rect x="68" y="30" width="80" height="116" rx="4" fill="#cfe9ff" />
      <g stroke="#9cc6e8" stroke-width="3"><path d="M68 68 H148 M68 106 H148" /></g>
      <circle cx="84" cy="58" r="8" fill="#e23b2a" />
      <rect x="98" y="46" width="12" height="20" rx="3" fill="#ffd34d" />
      <ellipse cx="130" cy="60" rx="12" ry="7" fill="#7ac74f" />
      <rect x="78" y="86" width="22" height="18" rx="3" fill="#fff" stroke="#9cc6e8" stroke-width="2" />
      <path d="M116 104 q8 -22 22 0z" fill="#f2a33a" />
      <ellipse cx="96" cy="136" rx="16" ry="8" fill="#a0603a" />
      <rect x="156" y="24" width="38" height="128" rx="8" fill="#e4e7f2" transform="skewY(8) translate(0 -22)" />
      <g transform="translate(232 92)">
        <path d="M-8 -26 q-8 -12 0 -24 M8 -26 q-8 -12 0 -24 M24 -26 q-8 -12 0 -24" stroke="#fff" stroke-width="4" fill="none" stroke-linecap="round" opacity=".8" />
        <rect x="-22" y="-20" width="60" height="44" rx="8" fill="#2b2f4a" />
        <rect x="-28" y="-24" width="72" height="8" rx="4" fill="#3c4266" />
        <rect x="-36" y="-12" width="14" height="6" rx="3" fill="#2b2f4a" />
        <rect x="38" y="-12" width="14" height="6" rx="3" fill="#2b2f4a" />
      </g>
    </template>

    <template v-else>
      <title>A quiz stage with three podiums and a question card under spotlights</title>
      <rect width="320" height="180" fill="#0e7f74" />
      <path d="M40 0 L0 180 H90Z M160 0 L118 180 H202Z M280 0 L230 180 H320Z" fill="#fff" opacity=".1" />
      <rect x="0" y="146" width="320" height="34" fill="#095a52" />
      <g transform="translate(160 54)">
        <rect x="-40" y="-36" width="80" height="62" rx="8" fill="#ffc83d" transform="rotate(-6)" />
        <text x="0" y="16" text-anchor="middle" font-family="Bungee, sans-serif" font-size="52" fill="#2a1c00" transform="rotate(-6)">?</text>
      </g>
      <g v-for="(x, i) in [70, 160, 250]" :key="x" :transform="`translate(${x} 0)`">
        <rect x="-30" y="112" width="60" height="38" rx="4" :fill="['#f2553d', '#8a5ae0', '#ffc83d'][i]" />
        <rect x="-30" y="112" width="60" height="8" fill="#000" opacity=".2" />
        <ellipse cx="0" cy="110" rx="12" ry="5" fill="#222" />
        <ellipse cx="0" cy="106" rx="9" ry="5" fill="#ff3b3b" />
        <circle cx="0" cy="88" r="10" fill="#f4f6ff" opacity=".85" />
      </g>
    </template>
  </svg>
</template>

<style scoped>
.art { display: block; width: 100%; height: 100%; }
</style>
