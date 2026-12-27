<template>
  <section class="card heat">
    <div class="card-head">
      <div>
        <h2>小时热力图</h2>
        <p>上传与下载合计 · {{ report.timezone }} · 含今日</p>
      </div>
      <div class="legend small muted">
        <i class="missing"></i>无记录<span>低</span><i v-for="i in 5" :key="i" :class="'level-' + i"></i>高
      </div>
    </div>
    <div class="card-body">
      <div class="readout toolbar small num">
        <button v-if="peak" class="btn sm ghost" type="button" @click="locatePeak">定位峰值</button>
        <span aria-live="polite">{{ status }}</span>
      </div>
      <div ref="board" class="board num">
        <div class="row hours" aria-hidden="true">
          <span></span><span v-for="h in 24" :key="h">{{ String(h - 1).padStart(2, '0') }}</span>
        </div>
        <div v-for="(row, index) in rows" :key="row.day" class="row">
          <span class="day">{{ row.day === report.today.day ? '今天' : row.day.slice(5) }}{{ row.estimated ? '*' : '' }}</span>
          <button v-for="(value, hour) in row.values" :key="hour"
            type="button" :class="[color(value), { selected: index * 24 + hour === selected }]"
            :aria-label="describe(row.day, hour, value)" :tabindex="index * 24 + hour === selected ? 0 : -1"
            @pointerenter="hover = index * 24 + hour" @pointerleave="hover = null"
            @focus="select(index * 24 + hour)" @click="select(index * 24 + hour)"
            @keydown="move($event, index * 24 + hour)"></button>
        </div>
      </div>
      <div v-if="report.inconsistent_days.length || report.estimated_hours" class="foot muted small">
        <span v-if="report.estimated_hours">标 * 的日期可能含按连接最后活动时间估算的小时用量。</span>
        <span v-if="report.inconsistent_days.length">{{ report.inconsistent_days.length }} 天的小时记录与日账不一致，总量以日账为准。</span>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, ref } from 'vue'
import { bytes } from '../lib/format.js'
import { hourLabel, peakHour } from '../lib/insights.js'

const props = defineProps({ report: { type: Object, required: true } })
const board = ref(null)
const rows = computed(() => Object.entries(props.report.hours).sort(([a], [b]) => b.localeCompare(a)).map(([day, values]) => ({
  day, values, estimated: props.report.estimated_days.includes(day),
})))
const peak = computed(() => peakHour(props.report.hours))
const peakIndex = computed(() => peak.value ? rows.value.findIndex(row => row.day === peak.value.day) * 24 + peak.value.hour : 0)
const selected = ref(peakIndex.value)
const hover = ref(null)
const describe = (day, hour, value) => day + ' · ' + hourLabel(hour) + ' · ' + (value == null ? '无记录' : bytes(value))
const status = computed(() => {
  const index = hover.value ?? selected.value
  const row = rows.value[Math.floor(index / 24)]
  return describe(row.day, index % 24, row.values[index % 24])
})
function color(value) {
  if (value == null) return 'missing'
  if (!value) return 'zero'
  return 'level-' + Math.ceil(5 * Math.sqrt(value / peak.value.value))
}
function select(index) {
  selected.value = index
  hover.value = null
}
function focus(index) {
  select(index)
  board.value?.querySelectorAll('button')[index]?.focus()
}
function locatePeak() { focus(peakIndex.value) }
function move(event, index) {
  const jump = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -24, ArrowDown: 24 }[event.key]
  if (!jump) return
  event.preventDefault()
  if (index + jump >= 0 && index + jump < rows.value.length * 24) focus(index + jump)
}
</script>

<style scoped>
.legend, .readout { display: flex; align-items: center; gap: 5px; }
.legend span { margin-left: 7px; }
.legend i { display: inline-block; width: 12px; height: 12px; border-radius: 3px; }
.readout { margin-bottom: 10px; min-height: 28px; }
.readout button { padding-left: 0; color: var(--accent); }
.board { overflow: auto; scroll-padding: 24px 0 0 48px; max-height: 360px; padding-bottom: 3px; }
.row { display: grid; grid-template-columns: 48px repeat(24, minmax(18px, 1fr)); align-items: center; gap: 4px; min-width: 580px; }
.row + .row { margin-top: 4px; }
.row span { color: var(--text-muted); font-size: 11px; }
.row .day { position: sticky; left: 0; z-index: 1; background: var(--surface-1); line-height: 22px; }
.hours { position: sticky; top: 0; z-index: 2; text-align: center; line-height: 22px; background: var(--surface-1); }
.row button { height: 22px; padding: 0; border-radius: 4px; border: none; cursor: pointer; }
.row button.selected, .row button:hover, .row button:focus-visible { outline: 2px solid var(--text-primary); outline-offset: -2px; }
.missing { background: repeating-linear-gradient(135deg, var(--surface-2) 0 4px, var(--surface-3) 4px 6px); }
.zero { background: var(--surface-3); }
.level-1 { background: color-mix(in srgb, var(--accent) 17%, var(--surface-1)); }
.level-2 { background: color-mix(in srgb, var(--accent) 34%, var(--surface-1)); }
.level-3 { background: color-mix(in srgb, var(--accent) 52%, var(--surface-1)); }
.level-4 { background: color-mix(in srgb, var(--accent) 75%, var(--surface-1)); }
.level-5 { background: var(--accent); }
.foot { margin-top: 8px; }
</style>
