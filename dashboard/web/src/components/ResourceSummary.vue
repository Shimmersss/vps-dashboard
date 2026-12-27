<template>
  <section class="card capacity">
    <div class="card-head">
      <h2>主机资源</h2>
      <NavLink class="detail" to="host">查看详情 <Icon name="right" :size="13" /></NavLink>
    </div>
    <div v-if="current" class="resource-body">
      <div v-for="metric in meters" :key="metric.title" class="meter num">
        <div><span><Icon :name="metric.icon" />{{ metric.title }}</span><b>{{ metric.value == null ? '—' : metric.value.toFixed(1) + '%' }}</b></div>
        <div class="bar-track" :aria-label="metric.title + ' 使用率'" role="meter" aria-valuemin="0" aria-valuemax="100" :aria-valuenow="metric.value">
          <div v-if="metric.value != null" class="bar-fill" :style="{ width: metric.value + '%', background: metric.color }"></div>
        </div>
        <small class="muted">{{ metric.note }}</small>
      </div>
      <div class="uptime muted"><Icon name="clock" :size="14" />已运行 {{ current.uptime != null ? duration(current.uptime) : '—' }}</div>
    </div>
    <div v-else class="empty">等待主机采样</div>
  </section>
</template>

<script setup>
import { computed } from 'vue'
import { state } from '../lib/state.js'
import { bytes, duration } from '../lib/format.js'
import NavLink from './NavLink.vue'
import Icon from './Icon.vue'

const current = computed(() => state.overview?.resources)
const meters = computed(() => {
  const { cpu, threads, ram, memory, disk, load } = current.value
  return [
    { title: 'CPU', value: cpu, icon: 'cpu', color: 'var(--series-1)', note: (threads || '—') + ' 逻辑核心　1 分钟负载 ' + (load ?? '—') },
    { title: '内存', value: memory, icon: 'layers', color: 'var(--series-2)', note: ram ? bytes(ram.available) + ' 可用 / ' + bytes(ram.total) : '暂无内存数据' },
    { title: '数据盘', value: disk?.percent, icon: 'storage', color: 'var(--series-3)', note: disk ? bytes(disk.free) + ' 可用 / ' + bytes(disk.total) : '暂无磁盘数据' },
  ]
})
</script>

<style scoped>
.capacity { display:flex; flex-direction:column; }
.detail,.meter span,.uptime { display:inline-flex; align-items:center; gap:6px; }
.detail { font-size:12px; gap:2px; }
.resource-body { flex:1; padding:12px 18px 15px; display:grid; align-content:space-between; gap:16px; }
.meter { display:grid; gap:6px; }
.meter > div:first-child { display:flex; justify-content:space-between; font-size:13px; }
.meter span { color:var(--text-secondary); }
.meter small,.uptime { font-size:12px; }
.uptime { border-top:1px solid var(--border); padding-top:12px; }
.bar-fill { transition: width .4s; }
@media(max-width:860px) { .resource-body { padding-inline:14px; } }
</style>
