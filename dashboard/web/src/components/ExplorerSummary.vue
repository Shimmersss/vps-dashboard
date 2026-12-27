<template>
  <dl class="totals">
    <div v-for="[name, value] in items" :key="name">
      <dt>{{ name }}</dt>
      <dd class="num">{{ value }}</dd>
    </div>
  </dl>
</template>

<script setup>
defineProps({ items: { type: Array, required: true } })
</script>

<style scoped>
.totals {
  margin: 0;
  padding: 14px 18px;
  background: var(--surface-2);
  border-block: 1px solid var(--border);
  display: grid;
  gap: 12px;
  grid-template-columns: repeat(4, minmax(0, 1fr));
}
dt { color: var(--text-secondary); font-size: 12px; }
dd { margin: 2px 0 0; font-size: clamp(16px, 1.4vw, 21px); font-weight: 620; letter-spacing: -.02em; overflow-wrap: anywhere; }
@media (max-width: 780px) { .totals { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
</style>
