<template>
  <section class="card distribution">
    <div class="card-head"><div><h2>{{ heading }}</h2><p>{{ note }}</p></div><NavLink class="small" to="insights">流量分析 →</NavLink></div>
    <div v-if="sum > 0" class="card-body">
      <div class="ring">
        <svg aria-hidden="true" viewBox="0 0 120 120">
          <circle v-for="(row, i) in segments" :key="i" cx="60" cy="60" r="52" fill="none" stroke-width="14"
            pathLength="100" :stroke="row.color" :stroke-dasharray="row.length + ' 100'" :stroke-dashoffset="-row.start" />
        </svg>
        <span class="num"><b>{{ bytes(sum) }}</b><small class="muted">合计</small></span>
      </div>
      <div class="labels">
        <div v-for="(row,i) in segments" :key="i" class="share-row num" :title="row.label + ' · ' + bytes(row.value)">
          <i :style="{ background: row.color }"></i><span>{{ row.label }}</span><b>{{ (100 * row.value / sum).toFixed(1) }}%</b>
        </div>
      </div>
    </div>
    <div v-else class="empty">暂无流量记录</div>
  </section>
</template>

<script setup>
import { computed } from 'vue'
import { state } from '../lib/state.js'
import { bytes } from '../lib/format.js'
import NavLink from './NavLink.vue'

const props = defineProps({ rows: Array, heading: String, note: String })
const sum = computed(() => props.rows.reduce((total, r) => total + r.value, 0))
const segments = computed(() => {
  const list = props.rows.filter(r => r.value > 0).sort((a, b) => b.value - a.value)
  if (list.length > 5) {
    const other = list.splice(4)
    list.push({ label: '其他', color: state.tokens.muted, value: other.reduce((n, r) => n + r.value, 0) })
  }
  let start = 0
  return list.map((row, i) => {
    const length = row.value / sum.value * 100
    const part = { ...row, start, length: list.length === 1 ? length : Math.max(length * .95, length - .65),
      color: row.color || state.tokens.series[i] }
    start += length
    return part
  })
})
</script>

<style scoped>
.distribution { display:flex; flex-direction:column; }
.card-body { flex:1; display:flex; flex-direction:column; align-items:center; justify-content:center; gap:14px; }
.ring { position:relative; width:132px; height:132px; display:grid; place-items:center; }
.ring svg { position:absolute; width:100%; height:100%; transform:rotate(-90deg); }
.ring span { display:grid; text-align:center; }
.ring b { font-size:15px; }
.labels { display:grid; gap:7px; width:100%; }
.share-row { display:flex; align-items:center; gap:8px; font-size:12.5px; }
.share-row span { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.share-row b { margin-left:auto; font-weight:600; }
.share-row i { width:9px; height:9px; border-radius:3px; flex:none; }
@media(min-width:535px) and (max-width:1040px) { .card-body { flex-direction:row; gap:30px; } .labels { width:55%; } }
</style>
