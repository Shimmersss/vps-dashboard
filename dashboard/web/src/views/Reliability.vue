<template>
  <div class="grid reliability" :data-engine="state.engine" :aria-busy="loading">
    <div class="toolbar controls">
      <div class="small muted" role="status">
        {{ state.engine === 'xray' ? 'Xray · 全部实例' : 'sing-box' }} ·
        {{ data ? stamp(data.now) + ' 更新 · ' + timezone : loading ? '正在读取探测记录…' : '读取失败' }}
        <span v-if="data && !data.enabled" class="tag">自动探测已关闭</span>
      </div>
      <Seg v-model="span" :options="ranges" label="统计时间范围" />
    </div>
    <div v-if="error" class="notice bad" role="alert">
      <span>{{ error }}{{ data ? '，当前展示上次快照。' : '' }}</span>
      <button class="btn sm" type="button" :disabled="loading" @click="load">重试</button>
    </div>
    <template v-if="data">
      <div v-if="data.worker_error" class="notice warn">上次探测任务中断 · {{ data.worker_error }}。以下仅统计已完成的轮次。</div>
      <div class="grid cols-4 stats">
        <Kpi label="探测成功率" :value="successRate(summary.samples, summary.failures)">
          {{ num(summary.samples) }} 次探测 · {{ num(summary.failures) }} 次失败
        </Kpi>
        <Kpi label="响应耗时 P95" :value="ms(summary.p95_ms)">
          {{ num(summary.timed) }} 次成功计时
        </Kpi>
        <Kpi label="最近一轮失败" :value="currentCount">
          {{ unknown }} 组缺测或过期
        </Kpi>
        <Kpi label="失败事件" :value="summary.samples ? num(summary.incident_count) : '—'">
          同一目标连续失败合并
        </Kpi>
      </div>
      <section class="card">
        <div class="card-head">
          <div>
            <h2>出口健康矩阵</h2>
            <p>点击格子查看各时段的探测结果。百分比按有记录的探测次数计算，圆点表示最近一轮状态。</p>
          </div>
          <div class="toolbar">
            <label class="small filter"><input v-model="onlyFailures" type="checkbox">仅看有失败的出口</label>
            <NavLink class="btn sm" to="exits">出口详情</NavLink>
          </div>
        </div>
        <div v-if="!grid.targets.length" class="empty">此来源暂无可探测的出口与目标。</div>
        <div v-else-if="!visible.length" class="empty">这段时间没有记录到失败。</div>
        <div v-else class="card-body">
          <div class="matrix" tabindex="0" role="region" aria-label="出口与目标探测结果">
            <table class="num">
              <thead>
                <tr><th scope="col">出口 / 目标</th><th v-for="name in grid.targets" :key="name" scope="col">{{ name }}</th></tr>
              </thead>
              <tbody>
                <tr v-for="line in visible" :key="line.key">
                  <th scope="row">{{ line.label }}<span v-if="line.tag !== line.label" class="sub">{{ line.instance || line.tag }}</span></th>
                  <td v-for="(item, i) in line.columns" :key="grid.targets[i]">
                    <button v-if="item" class="cell" type="button" :class="item.status"
                      :aria-pressed="item.key === cell?.key" aria-controls="path-diagnostic"
                      @click="select(item)">
                      <span><i></i>{{ statusLabel[item.status] }}</span>
                      <b>{{ successRate(item.samples, item.failures) }}</b>
                      <small>P95 {{ ms(item.p95_ms) }}</small>
                    </button>
                    <span v-else class="muted small">未配置</span>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <p class="muted small note">
            <span v-if="!summary.samples">所选时段没有探测样本。</span>
            <span v-else-if="summary.statuses.archived">标为“仅历史”的目标也计入时段统计。</span>
            最近一轮缺少目标或样本超过 {{ duration(data.stale_after) }} 时，当前状态为未知。
          </p>
        </div>
      </section>

      <div v-if="selected" id="path-diagnostic" class="grid cols-2 detail">
        <section class="card">
          <div class="card-head">
            <div>
              <h2>{{ selected.line.label }} → {{ cell.target }}</h2>
              <p v-if="cell.last_at">最近记录 {{ stamp(cell.last_at) }} · {{ cell.last_ok ? '成功 ' + ms(cell.last_ms) : '失败' }}</p>
              <p v-else>所选时段内该目标没有探测记录。</p>
            </div>
            <span class="tag" :class="{ bad: cell.status === 'failed', on: cell.status === 'ok' }">{{ statusLabel[cell.status] }}</span>
          </div>
          <div class="card-body drill">
            <div class="toolbar legend small">
              <span class="legend-key"><i class="pass"></i>全成功</span>
              <span class="legend-key"><i class="mixed"></i>部分失败</span>
              <span class="legend-key"><i class="fail"></i>全失败</span>
              <span class="legend-key"><i class="blank"></i>无样本</span>
            </div>
            <div>
              <div class="strip" role="group" :aria-label="'探测时段，每格 ' + duration(data.step)">
                <button v-for="(bucket, i) in cell.bins" :key="i" type="button"
                  :class="binClass(bucket)" :aria-label="describe(i)" :title="describe(i)"
                  :aria-pressed="bin === i" @click="bin = bin === i ? null : i"></button>
              </div>
              <div class="axis muted small num"><span>{{ stamp(data.since) }}</span><span>{{ stamp(data.now) }}</span></div>
            </div>
            <div class="period num" aria-live="polite">
              <b>{{ bin == null ? '全部时段' : binTime(bin) }}</b>
              <span>{{ num(period.samples) }} 次探测 · {{ num(period.failures) }} 次失败 · P95 {{ ms(period.p95_ms) }}</span>
            </div>
            <div v-if="cell.reasons.length" class="toolbar">
              <span class="small muted">全时段常见错误</span>
              <span v-for="[reason, count] in cell.reasons" :key="reason" class="tag">{{ reason || '未知错误' }} × {{ num(count) }}</span>
            </div>
            <div v-if="comparison" class="small muted">{{ comparison }}</div>
            <div v-if="network" class="small muted">
              同期上游 TCP 的 RTT P90 峰值为 {{ ms(network.peak_p90_ms) }}，重传率为
              {{ network.retrans_pct == null ? '—' : network.retrans_pct + '%' }}。共 {{ num(network.samples) }} 次采样，最后记录于 {{ stamp(network.last_at) }}。
            </div>
          </div>
        </section>
        <section class="card">
          <div class="card-head">
            <div>
              <h2>失败回溯 · {{ cell.target }}</h2>
              <p>{{ selected.line.label }} · 共 {{ num(cell.incident_count) }} 起{{ cell.incident_count > cell.incidents.length ? '，展示最近 ' + cell.incidents.length + ' 起' : '' }}</p>
            </div>
          </div>
          <div v-if="bin != null" class="card-body toolbar">
            <span class="small muted">已筛选与所选时段重叠的事件</span>
            <button class="btn sm" type="button" @click="bin = null">全部时段</button>
          </div>
          <ol v-if="events.length" class="events num">
            <li v-for="event in events" :key="event.start" :class="{ fixed: event.recovered }">
              <div class="toolbar"><b>{{ event.error || '探测失败' }}</b><span class="small muted">连续 {{ event.count }} 轮</span></div>
              <div class="small muted">{{ stamp(event.start) }}{{ event.last !== event.start ? ' — ' + stamp(event.last) : '' }}</div>
              <div class="small">{{ event.recovered ? stamp(event.recovered) + ' 探测恢复' : '后续采样尚未确认恢复' }}</div>
            </li>
          </ol>
          <div v-else-if="period.failures" class="empty">该时段的失败较早，已超出明细展示范围。</div>
          <div v-else class="empty">{{ period.samples ? '所选目标在此时段没有失败记录。' : '暂无样本。' }}</div>
        </section>
      </div>
      <section class="card">
        <div class="card-head">
          <div><h2>同期告警</h2><p>包括时段开始前已触发且仍在持续的告警{{ data.alerts_truncated ? '，按触发时间展示最近 50 条' : '' }}。</p></div>
          <NavLink class="btn sm" to="alerts">查看告警</NavLink>
        </div>
        <ol v-if="data.alerts.length" class="events alerts num">
          <li v-for="alert in data.alerts" :key="alert.id" :class="{ fixed: alert.resolved }">
            <div>{{ alert.message }}</div>
            <div class="small muted">{{ stamp(alert.opened) }} 触发 · {{ alert.resolved ? stamp(alert.resolved) + ' 解除' : alert.acked ? '已确认，未解除' : '待处理' }}</div>
          </li>
        </ol>
        <div v-else class="empty">所选时段暂无相关告警。</div>
      </section>
    </template>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import Kpi from '../components/Kpi.vue'
import NavLink from '../components/NavLink.vue'
import Seg from '../components/Seg.vue'
import { get } from '../lib/api.js'
import { duration, num } from '../lib/format.js'
import { compareRound, incidentsInPeriod, matrix, selection, statusLabel, successRate } from '../lib/reliability.js'
import { state } from '../lib/state.js'

const ranges = [{ value: '1h', label: '1 小时' }, { value: '6h', label: '6 小时' }, { value: '24h', label: '24 小时' }, { value: '7d', label: '7 天' }]
const span = ref('24h')
const loading = ref(false)
const error = ref('')
const data = shallowRef(null)
const onlyFailures = ref(false)
const selectedKey = ref('')
const bin = ref(null)

const timezone = computed(() => state.overview?.timezone || 'UTC')
const clock = computed(() => new Intl.DateTimeFormat('zh-CN', {
  timeZone: timezone.value, hour12: false, month: '2-digit', day: '2-digit',
  hour: '2-digit', minute: '2-digit', second: '2-digit',
}))
const stamp = seconds => clock.value.format(seconds * 1000)
const ms = value => value == null ? '—' : num(value) + ' ms'
const summary = computed(() => data.value.summary)
const unknown = computed(() => (summary.value.statuses.missing || 0) + (summary.value.statuses.stale || 0))
const currentCount = computed(() => {
  const { ok = 0, failed = 0 } = summary.value.statuses
  return ok + failed ? failed + ' / ' + (ok + failed) : '—'
})
const grid = computed(() => matrix(data.value.rows))
const visible = computed(() => grid.value.lines.filter(l => !onlyFailures.value || [...l.cells.values()].some(c => c.failures)))
const selected = computed(() => selection(visible.value, selectedKey.value))
const cell = computed(() => selected.value?.cell)
const comparison = computed(() => compareRound(grid.value.lines, selected.value))
const network = computed(() => selected.value.line.network)
const events = computed(() => incidentsInPeriod(cell.value, bin.value, data.value.since, data.value.step))
const period = computed(() => {
  if (bin.value == null) return cell.value
  const [samples, failures, p95_ms] = cell.value.bins[bin.value]
  return { samples, failures, p95_ms }
})
function select(target) {
  selectedKey.value = target.key
  bin.value = null
}
function binClass([samples, failures]) {
  if (!samples) return 'blank'
  if (!failures) return 'pass'
  return samples === failures ? 'fail' : 'mixed'
}
function binTime(i) {
  const start = data.value.since + i * data.value.step
  return stamp(start) + ' — ' + stamp(start + data.value.step)
}
function describe(i) {
  const [samples, failures, p95] = cell.value.bins[i]
  return binTime(i) + ' · ' + samples + ' 次探测 · ' + failures + ' 次失败 · P95 ' + ms(p95)
}

let ticket = 0
let timer
async function load() {
  const id = ++ticket
  loading.value = true
  try {
    const result = await get('api/reliability', { range: span.value, engine: state.engine })
    if (ticket !== id) return
    data.value = result
    if (selected.value?.cell.key !== selectedKey.value) bin.value = null
    selectedKey.value = selected.value?.cell.key || ''
    error.value = ''
  } catch (e) {
    if (ticket === id) error.value = e.message
  } finally {
    if (ticket === id) loading.value = false
  }
}
watch([span, () => state.engine], () => {
  data.value = null
  error.value = ''
  bin.value = null
  load()
})
watch(onlyFailures, () => { bin.value = null })
function refreshVisible() {
  if (!document.hidden && !loading.value) load()
}
onMounted(() => {
  load()
  timer = setInterval(refreshVisible, 60000)
  document.addEventListener('visibilitychange', refreshVisible)
})
onBeforeUnmount(() => {
  ticket++
  clearInterval(timer)
  document.removeEventListener('visibilitychange', refreshVisible)
})
</script>

<style scoped>
.reliability { min-width: 0; grid-template-columns: minmax(0, 1fr); }
.controls, .axis { justify-content: space-between; }
.filter, .axis { display: flex; gap: 6px; align-items: center; }
.filter { cursor: pointer; }
.filter input { margin: 0; accent-color: var(--accent); }
.matrix { overflow-x: auto; max-height: 450px; }
.matrix table { width: 100%; border-spacing: 5px; font-size: 13px; }
.matrix th { background: var(--surface-1); text-align: left; font-weight: 550; max-width: 180px; overflow-wrap: anywhere; }
.matrix thead th { position: sticky; top: 0; z-index: 1; color: var(--text-secondary); font-size: 12px; padding: 5px 10px; }
.matrix th:first-child { position: sticky; left: 0; padding-left: 0; min-width: 102px; }
.matrix thead th:first-child { z-index: 2; }
.matrix td { padding: 0; text-align: center; }
.cell { width: 100%; min-width: 104px; border: 1px solid transparent; border-radius: 9px; text-align: left; cursor: pointer; background: var(--surface-2); color: var(--text-secondary); padding: 8px 10px; display: grid; gap: 2px; line-height: 1.35; }
.cell span { display: flex; align-items: center; gap: 5px; font-size: 11px; }
.cell i { background: currentColor; width: 6px; height: 6px; border-radius: 50%; }
.cell b { font-size: 17px; color: var(--text-primary); }
.cell small { font-size: 11px; color: var(--text-secondary); }
.cell.ok { background: color-mix(in srgb, var(--status-good) 10%, var(--surface-1)); color: var(--good-text); }
.cell.failed { background: color-mix(in srgb, var(--status-critical) 12%, var(--surface-1)); color: var(--critical-text); }
.cell.stale { background: color-mix(in srgb, var(--status-warning) 12%, var(--surface-1)); color: var(--warning-text); }
.cell:hover { border-color: var(--border-strong); }
.cell[aria-pressed="true"] { border-color: var(--accent); box-shadow: inset 0 0 0 1px var(--accent); }
.note { margin: 6px 0 0; }
.detail { overflow-wrap: anywhere; }
.drill { display: grid; gap: 12px; }
.strip { display: grid; grid-template-columns: repeat(24, 1fr); gap: 3px; padding: 2px; }
.strip button { border: 0; padding: 0; height: 34px; border-radius: 4px; cursor: pointer; }
.strip button:hover, .strip button[aria-pressed="true"] { outline: 2px solid var(--text-primary); outline-offset: 1px; }
.pass { background: var(--status-good); }
.mixed { background: var(--status-warning); }
.fail { background: var(--status-critical); }
.blank { background: var(--surface-3); }
.legend { gap: 12px; color: var(--text-secondary); }
.axis { margin-top: 6px; }
.period { border-radius: 8px; display: grid; padding: 10px 12px; background: var(--surface-2); gap: 3px; font-size: 13px; }
.drill .tag { white-space: normal; overflow-wrap: anywhere; }
.events { list-style: none; margin: 4px 0 12px; padding: 0 18px 0 32px; max-height: 294px; overflow-y: auto; }
.events li { position: relative; padding: 8px 0 8px 16px; border-left: 1px solid var(--border-strong); font-size: 13px; display: grid; gap: 3px; overflow-wrap: anywhere; }
.events li::before { content: ""; position: absolute; left: -5px; top: 13px; width: 9px; height: 9px; background: var(--status-critical); border-radius: 50%; box-shadow: 0 0 0 3px var(--surface-1); }
.events li.fixed::before { background: var(--status-good); }
@media (max-width: 640px) {
  .stats { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
  .stats :deep(.kpi) { padding: 12px; }
  .stats :deep(.k-value) { font-size: 20px; }
  .matrix th:first-child { min-width: 80px; max-width: 104px; }
  .strip { gap: 2px; }
  .axis { font-size: 11px; }
  .controls :deep(.seg) { flex: 1; }
  .controls :deep(.seg button) { flex: 1; padding-inline: 5px; }
}
</style>
