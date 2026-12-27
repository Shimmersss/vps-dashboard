<template>
  <div class="grid primary-stats">
    <Kpi label="实时速率" :value="ready ? rate(up + down) : '—'">
      <template #icon><Icon name="speed" /></template>
      <template v-if="ready"><span class="legend-key"><i class="sw-1"></i>↓ {{ rate(down) }}</span><span class="legend-key"><i class="sw-2"></i>↑ {{ rate(up) }}</span></template>
      <span v-else>等待连续有效采样</span>
    </Kpi>
    <Kpi label="今日流量" :value="bytes(today)">
      <template #icon><Icon name="transfer" /></template>
      <span>↓ {{ bytes(todayDown) }}</span><span>↑ {{ bytes(todayUp) }}</span>
    </Kpi>
    <Kpi label="累计流量" :value="bytes(total)">
      <template #icon><Icon name="layers" /></template>
      <span>{{ since ? '自 ' + datetime(since).split(' ')[0] : '自接入面板起' }}</span>
    </Kpi>
    <Kpi :label="onlineLabel" :value="online">
      <template #icon><Icon name="clients" /></template>
      <slot />
    </Kpi>
  </div>
  <div class="grid monitor-row">
    <section class="card throughput">
      <div class="card-head">
        <div><h2>实时吞吐</h2><p>{{ xray ? 'Xray 入站 · 2 秒采样' : 'sing-box · 代理有效载荷' }}</p></div>
        <div class="toolbar">
          <Seg v-if="!xray" v-model="mode" :options="modes" label="实时视图" />
          <Seg v-model="seconds" :options="ranges" label="实时图时间范围" />
        </div>
      </div>
      <div class="card-body">
        <Chart v-if="samples.length" :key="mode" :option="option" height="226px" label="实时吞吐折线图" />
        <div v-else class="empty">等待速率样本</div>
        <div class="stats-footer small num">
          <span>采样峰值 <b>{{ stats ? rate(stats.peak) : '—' }}</b></span>
          <span>平均速率 <b>{{ stats ? rate(stats.mean) : '—' }}</b></span>
          <NavLink to="live">{{ xray ? '查看速率' : '查看连接' }} <Icon name="right" :size="13" /></NavLink>
        </div>
      </div>
    </section>
    <ResourceSummary />
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'
import Kpi from './Kpi.vue'
import Chart from './Chart.vue'
import Seg from './Seg.vue'
import NavLink from './NavLink.vue'
import Icon from './Icon.vue'
import ResourceSummary from './ResourceSummary.vue'
import { state, label, outboundTags } from '../lib/state.js'
import { rate, bytes, datetime } from '../lib/format.js'
import { realtimeOption } from '../lib/options.js'

const props = defineProps({
  xray: Boolean, ready: Boolean, up: Number, down: Number, todayUp: Number, todayDown: Number,
  total: Number, since: Number, onlineLabel: String, online: String, history: Array,
})
const today = computed(() => props.todayUp + props.todayDown)
const mode = ref('total')
const seconds = ref(300)
const modes = [{ value: 'total', label: '上下行' }, { value: 'outbound', label: '按出口' }]
const ranges = [{ value: 60, label: '1 分钟' }, { value: 300, label: '5 分钟' }]
const samples = computed(() => {
  const list = props.history || []
  const cutoff = list.at(-1)?.t - seconds.value * 1000
  return list.filter(s => s.t >= cutoff)
})
const stats = computed(() => {
  const valid = samples.value.filter(s => s.up != null && s.down != null).map(s => s.up + s.down)
  return valid.length ? { peak: Math.max(...valid), mean: valid.reduce((a, b) => a + b, 0) / valid.length } : null
})
const option = computed(() => realtimeOption(state.tokens, samples.value, mode.value, outboundTags(), tag => label('outbound', tag)))
</script>

<style scoped>
.primary-stats { grid-template-columns:repeat(4,minmax(0,1fr)); }
.primary-stats :deep(.kpi) { gap:6px; padding:17px 18px; }
.primary-stats :deep(.k-label svg) { color:var(--accent); }
.primary-stats :deep(.kpi:nth-child(2) svg) { color:var(--good-text); }
.primary-stats :deep(.kpi:nth-child(3) svg) { color:var(--series-3); }
.primary-stats :deep(.kpi:nth-child(4) svg) { color:var(--series-4); }
.primary-stats :deep(.k-value) { font-size:clamp(22px,1.94vw,31px); letter-spacing:-.035em; }
.primary-stats :deep(.k-sub) { gap:3px 10px; color:var(--text-muted); }
.monitor-row { grid-template-columns:minmax(0,2.25fr) minmax(260px,1fr); }
.throughput { display:flex; flex-direction:column; }
.throughput .card-body { flex:1; display:flex; flex-direction:column; justify-content:space-between; gap:10px; }
.stats-footer { display:flex; align-items:center; flex-wrap:wrap; gap:8px 20px; padding-top:12px; border-top:1px solid var(--border); color:var(--text-muted); }
.stats-footer b { font-weight:550; color:var(--text-primary); margin-left:3px; }
.stats-footer a { margin-left:auto; display:flex; align-items:center; gap:2px; }
@media(max-width:1190px) {
  .primary-stats { grid-template-columns:repeat(2,minmax(0,1fr)); }
}
@media(max-width:1040px) {
  .monitor-row { grid-template-columns:minmax(0,1fr); }
}
@media(max-width:600px) {
  .primary-stats :deep(.kpi) { padding:13px; gap:4px; }
  .primary-stats :deep(.k-value) { font-size:clamp(16px,4.6vw,22px); }
  .primary-stats :deep(.k-label) { font-size:12px; }
  .primary-stats :deep(.k-sub) { font-size:11px; }
  .stats-footer { gap:8px; }
}
</style>
