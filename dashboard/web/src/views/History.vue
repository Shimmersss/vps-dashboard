<template>
  <div class="grid">
    <section class="card">
      <div class="card-head">
        <div>
          <h2>连接历史</h2>
          <p>按来源 IP、目标、协议、入口分组。时间范围按最近活动选取，流量为所选连接从开始到现在的累计值。</p>
          <p v-if="filters.outbound">仅合计最近记录的出口为「{{ label('outbound', filters.outbound) }}」的连接。</p>
        </div>
        <div class="toolbar">
          <button class="icon-btn" type="button" aria-label="刷新连接历史" :disabled="loading" @click="load"><Icon name="refresh" /></button>
          <ExportLink v-if="!loading && !error && total" kind="history" :params="params">
            {{ total > 2000 ? '导出前 2,000 组' : '导出 CSV' }}
          </ExportLink>
        </div>
      </div>
      <ExplorerFilters v-model="filters" :rows="rows" />
      <p v-if="state.overview?.features?.client_rules" class="history-note small muted">客户端规则列按当前已发布规则推算，不代表设备实际已应用。直连流量未经过 VPS 时不会记录。</p>
      <div v-if="error" class="notice bad" role="alert">历史查询失败。{{ error }} <button class="btn sm" type="button" @click="load">重试</button></div>
      <div v-if="rulesError" class="notice warn" role="alert">{{ rulesError }}</div>
      <ExplorerSummary v-if="summary" :items="totals" />
      <div class="card-body flush" :aria-busy="loading">
        <DataTable ref="table" :columns="columns" :rows="rows" :total="total" :page-size="limit" :sort="sort" :dir="dir" :loading="loading" :empty="error ? '查询失败' : '没有符合条件的历史记录'" @sort="onSort" @page="onPage">
          <template #cell-client_rules="{ row }">
            <div v-if="!rulesError" class="rule-cell">
              <span class="small muted">{{ row.client_rule ? ruleActions[row.client_rule.action] : '基础规则' }}</span>
              <button v-if="row.client_rule_target" class="btn sm" type="button" @click="selectedTarget = row">设置规则</button>
              <span v-else class="small muted">目标不可识别</span>
            </div>
            <span v-else class="small muted">规则不可用</span>
          </template>
          <template #cell-ip="{ row }"><IpCell :ip="row.ip" /></template>
          <template #cell-domain="{ row }"><button class="ip-link" type="button" :title="'精确筛选 ' + row.domain" @click="filters.domain = row.domain">{{ row.domain }}</button></template>
          <template #cell-inbound="{ row }">{{ label('inbound', row.inbound) }}</template>
          <template #cell-outbounds="{ row }">
            <span v-for="o in (row.outbounds || '').split(',').filter(Boolean)" :key="o" class="legend-key"><i :class="swatch(o)"></i>{{ label('outbound', o) }}&nbsp;</span>
          </template>
          <template #cell-online="{ row }">
            <NavLink v-if="row.online" class="tag on" to="live" :query="{ ...groupQuery(row), outbound: filters.outbound }" :title="'查看 ' + row.domain + ' 的实时连接'">{{ row.online }} 在线 ↗</NavLink>
            <span v-else class="muted">0</span>
          </template>
          <template #cell-upload="{ row }">{{ bytes(row.upload) }}</template>
          <template #cell-download="{ row }">{{ bytes(row.download) }}</template>
          <template #cell-total="{ row }">{{ bytes(row.total) }}</template>
          <template #cell-last_seen="{ row }"><span :title="datetime(row.last_seen)">{{ ago(row.last_seen) }}</span></template>
        </DataTable>
      </div>
    </section>
    <ClientRuleDialog v-if="selectedTarget" :initial="{ ...selectedTarget.client_rule_target, action: selectedTarget.client_rule?.action || 'proxy', note: '来自连接历史' }" :matched="selectedTarget.client_rule" from-history @close="selectedTarget = null" @saved="rulesSaved" />
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import ClientRuleDialog from '../components/ClientRuleDialog.vue'
import DataTable from '../components/DataTable.vue'
import ExplorerFilters from '../components/ExplorerFilters.vue'
import ExplorerSummary from '../components/ExplorerSummary.vue'
import ExportLink from '../components/ExportLink.vue'
import IpCell from '../components/IpCell.vue'
import NavLink from '../components/NavLink.vue'
import Icon from '../components/Icon.vue'
import { ruleActions } from '../lib/clientRules.js'
import { filtersFrom, groupQuery } from '../lib/explorer.js'
import { get } from '../lib/api.js'
import { state, label, outboundTags, toast } from '../lib/state.js'
import { route } from '../lib/router.js'
import { ago, bytes, datetime, num } from '../lib/format.js'

const baseColumns = [
  { key: 'ip', label: '来源 IP' }, { key: 'domain', label: '目标' }, { key: 'protocol', label: '协议' }, { key: 'inbound', label: '入口' },
  { key: 'outbounds', label: '出口' }, { key: 'connections', label: '合并连接', align: 'right', format: num },
  { key: 'online', label: '在线', align: 'right' }, { key: 'upload', label: '上传', align: 'right' }, { key: 'download', label: '下载', align: 'right' },
  { key: 'total', label: '总流量', align: 'right' }, { key: 'last_seen', label: '最近活动', align: 'right' },
]
const selectedTarget = ref(null)
const columns = computed(() => state.overview?.features?.client_rules ? [...baseColumns, { key: 'client_rules', label: '客户端规则', sortable: false }] : baseColumns)
const limit = 100
const rows = shallowRef([])
const total = ref(0)
const summary = shallowRef(null)
const loading = ref(true)
const error = ref('')
const rulesError = ref('')
const filters = ref(filtersFrom(route.query))
const sort = ref('last_seen')
const dir = ref('desc')
const offset = ref(0)
const table = ref(null)
const params = computed(() => ({ ...filters.value, q: filters.value.q.trim(), sort: sort.value, dir: dir.value }))
const swatch = tag => { const i = outboundTags().indexOf(tag); return i >= 0 && i < 8 ? 'sw-' + (i + 1) : 'sw-muted' }
const totals = computed(() => [
  ['匹配分组', num(total.value)], ['合并连接', num(summary.value.connections)],
  ['下载总量', bytes(summary.value.download)], ['上传总量', bytes(summary.value.upload)],
])

let request = 0
let pending
async function load() {
  clearTimeout(pending)
  const id = ++request
  loading.value = true
  error.value = ''
  rulesError.value = ''
  rows.value = []
  try {
    const d = await get('api/history', { ...params.value, limit, offset: offset.value })
    if (request !== id) return
    if (!d.summary && (filters.value.min_bytes || filters.value.domain || filters.value.inbound || filters.value.outbound || filters.value.protocol)) {
      throw new Error('当前服务端不支持精确筛选，请同步升级面板后端。')
    }
    if (offset.value && d.total <= offset.value) { restart(); return }
    rows.value = d.rows
    total.value = d.total
    summary.value = d.summary
    rulesError.value = d.client_rules_error || ''
  } catch (e) {
    if (request === id) {
      error.value = e.message
      total.value = 0
      summary.value = null
    }
  } finally {
    if (request === id) loading.value = false
  }
}
function restart(delay = 0) {
  // Invalidate the previous response as soon as filters change, including the debounce gap.
  request++
  clearTimeout(pending)
  offset.value = 0
  table.value?.reset()
  rows.value = []
  summary.value = null
  error.value = rulesError.value = ''
  total.value = 0
  loading.value = true
  pending = setTimeout(load, delay)
}
function onSort(e) { sort.value = e.key; dir.value = e.dir; restart() }
function onPage(e) { offset.value = e.offset; load() }
function rulesSaved() { toast('规则已发布，请在客户端更新对应配置'); load() }
watch(filters, () => restart(250), { deep: true })
watch(() => route.query, value => { filters.value = filtersFrom(value) })
onMounted(load)
onBeforeUnmount(() => { request++; clearTimeout(pending) })
</script>

<style scoped>
.history-note { padding: 0 18px 12px; margin: 0; }
.rule-cell { display: flex; align-items: center; gap: 8px; white-space: nowrap; }
</style>
