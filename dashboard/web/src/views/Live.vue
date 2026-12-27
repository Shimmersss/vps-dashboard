<template>
  <section class="card">
    <div class="card-head">
      <div>
        <h2>当前连接 <span v-if="data" class="tag" :class="{ warn: paused || error }">{{ paused ? '已冻结' : error ? '上次采样' : '更新于' }} {{ shortTime(data.at) }}</span></h2>
        <p>每 2 秒刷新一次。点击目标查看路径、流量和同组历史。</p>
      </div>
      <div class="toolbar">
        <button class="btn sm" type="button" :disabled="!data" @click="toggle"><Icon :name="paused ? 'play' : 'pause'" :size="14" />{{ paused ? '继续刷新' : '冻结快照' }}</button>
        <button class="btn sm" type="button" :disabled="!data" @click="toggleCompare">{{ baseline ? '结束对比' : '对比快照' }}</button>
        <button class="btn sm" type="button" :disabled="!visible.length" title="导出全部匹配项，含来源 IP 和目标" @click="download('live', visible, sampleTime)">
          <Icon name="download" :size="14" />导出 CSV
        </button>
      </div>
    </div>
    <div v-if="error" class="notice bad" role="alert">刷新失败，{{ data ? '保留上次快照' : '暂时没有数据' }}。{{ error }}</div>
    <ExplorerFilters v-model="filters" live :rows="rows" />
    <div v-if="comparison" class="comparison">
      <span class="small muted">基准快照 {{ shortTime(baseline.at) }}</span>
      <Seg v-model="scope" :options="scopes" label="对比范围" />
      <span class="small muted">{{ scope === 'gone' ? '显示基准时的数据，当前快照中已找不到这些连接。' : '按连接 ID 和开始时间比较两次采样。' }}</span>
    </div>
    <ExplorerSummary v-if="data" :items="totals" />
    <div class="card-body flush">
      <DataTable ref="table" :columns="columns" :rows="visible" row-key="id" sort="rate" :page-size="100" :loading="loading" :empty="empty" :note="note">
        <template #cell-ip="{ row }"><IpCell :ip="row.ip" :sub="geo(row.ip)" /></template>
        <template #cell-domain="{ row }">
          <button class="ip-link" type="button" :title="row.destination" @click="selected = { row, at: sampleTime }">{{ row.domain || '未知目标' }}</button>
          <span class="sub">{{ row.protocol }} <span v-if="scope !== 'gone' && comparison?.added.has(row.id)" class="tag on">新增</span></span>
        </template>
        <template #cell-inbound="{ row }">{{ label('inbound', row.inbound) }}</template>
        <template #cell-rule_label="{ row }"><span class="tag" :title="row.rule">{{ ruleText(row.rule_label) }}</span></template>
        <template #cell-outbound="{ row }"><span class="legend-key"><i :class="swatch(row.outbound)"></i>{{ label('outbound', row.outbound) }}</span></template>
        <template #cell-rate="{ row }"><span>↓ {{ rate(row.rd) }}</span><span class="sub">↑ {{ rate(row.ru) }}</span></template>
        <template #cell-total="{ row }">{{ bytes(row.total) }}</template>
        <template #cell-age="{ row }">{{ row.age == null ? '—' : duration(row.age) }}</template>
        <template #cell-action="{ row }">
          <NavLink v-if="scope === 'gone'" class="btn sm" to="history" :query="groupQuery(row)">同组历史</NavLink>
          <button v-else class="btn sm danger" type="button" @click="close(row)">断开</button>
        </template>
      </DataTable>
    </div>
    <ExplorerConnection v-if="selected" :row="selected.row" :at="selected.at" @close="selected = null" @target="filterTarget" />
  </section>
</template>

<script setup>
import { computed, ref, shallowRef, watch } from 'vue'
import DataTable from '../components/DataTable.vue'
import IpCell from '../components/IpCell.vue'
import Icon from '../components/Icon.vue'
import Seg from '../components/Seg.vue'
import NavLink from '../components/NavLink.vue'
import ExplorerFilters from '../components/ExplorerFilters.vue'
import ExplorerSummary from '../components/ExplorerSummary.vue'
import ExplorerConnection from '../components/ExplorerConnection.vue'
import { get, post } from '../lib/api.js'
import { label, outboundTags, ruleText, toast } from '../lib/state.js'
import { route } from '../lib/router.js'
import { bytes, rate, duration, num, shortTime } from '../lib/format.js'
import { confirmAction } from '../lib/confirm.js'
import { useGeo } from '../lib/geo.js'
import { compareSnapshots, download, filterConnections, filtersFrom, groupQuery, snapshot, summarize } from '../lib/explorer.js'
import { useExplorerPoll } from '../lib/explorerPoll.js'

const { data, error, loading, paused, load, toggle } = useExplorerPoll(async () => snapshot(await get('api/connections')), 2000)
const filters = ref(filtersFrom(route.query, true))
const rows = computed(() => data.value?.rows || [])
const filtered = computed(() => filterConnections(rows.value, filters.value))
const { geo } = useGeo()
const table = ref(null)
const selected = shallowRef(null)
const baseline = shallowRef(null)
const scope = ref('all')
const comparison = computed(() => baseline.value && compareSnapshots(baseline.value, data.value, filters.value))
const added = computed(() => comparison.value ? filtered.value.filter(row => comparison.value.added.has(row.id)) : [])
const scopes = computed(() => [
  { value: 'all', label: '当前 ' + filtered.value.length },
  { value: 'added', label: '新增 ' + added.value.length },
  { value: 'gone', label: '消失 ' + comparison.value.gone.length },
])
const visible = computed(() => scope.value === 'gone' ? comparison.value.gone : scope.value === 'added' ? added.value : filtered.value)
const sampleTime = computed(() => scope.value === 'gone' ? baseline.value.at : data.value?.at)
const note = computed(() => sampleTime.value ? '采样于 ' + shortTime(sampleTime.value) : '')
const empty = computed(() => error.value && !data.value ? '未获取到快照' : !rows.value.length && scope.value === 'all' ? '当前没有活动连接' : '没有符合条件的连接')
const totals = computed(() => {
  const s = summarize(visible.value)
  return [
    ['连接 / 来源 IP', num(visible.value.length) + ' / ' + num(s.ips)],
    ['下载速率', rate(s.rd)], ['上传速率', rate(s.ru)], ['已传输', bytes(s.bytes)],
  ]
})
const columns = [
  { key: 'ip', label: '来源' }, { key: 'domain', label: '目标' }, { key: 'inbound', label: '入口' },
  { key: 'rule_label', label: '分流规则' }, { key: 'outbound', label: '出口' },
  { key: 'rate', label: '速率', align: 'right' }, { key: 'total', label: '已传输', align: 'right' },
  { key: 'age', label: '时长', align: 'right' }, { key: 'action', label: '', sortable: false },
]
const swatch = tag => { const i = outboundTags().indexOf(tag); return i >= 0 && i < 8 ? 'sw-' + (i + 1) : 'sw-muted' }
watch(() => route.query, query => { filters.value = filtersFrom(query, true) })
watch([filters, scope], () => table.value?.reset(), { deep: true })

function filterTarget(domain) {
  filters.value = filtersFrom({ domain }, true)
  selected.value = null
}
function toggleCompare() {
  scope.value = 'all'
  baseline.value = baseline.value ? null : data.value
  if (paused.value && baseline.value) toggle()
}
async function close(row) {
  const ok = await confirmAction({ title: '断开连接', message: '断开 ' + row.ip + ' → ' + row.domain + '？仅关闭这一条连接，客户端可能自动重连。', confirm: '断开', danger: true })
  if (!ok) return
  try {
    const r = await post('api/connections/close', { id: row.id })
    toast(r.ok ? '已断开' : '连接可能已结束', r.ok ? 'ok' : 'info')
    load()
  } catch (e) { toast(e.message, 'error') }
}
</script>

<style scoped>
.comparison { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; margin: 0 18px 16px; }
.comparison :deep(.seg) { flex-wrap: wrap; }
</style>
