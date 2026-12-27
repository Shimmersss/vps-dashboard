<template>
  <section class="card">
    <div class="card-head">
      <div><h2>客户端 IP</h2><p>自开始采集以来的累计流量。点击 IP 查看详情，属地与运营商由离线库估算。</p></div>
      <button class="btn sm" type="button" :disabled="!rows.length" title="导出全部匹配项，含 IP 与属地" @click="download('ips', rows, data.at)">
        <Icon name="download" :size="14" />导出 CSV
      </button>
    </div>
    <div v-if="error" class="notice bad" role="alert">刷新失败，{{ data ? '保留上次结果' : '暂时没有数据' }}。{{ error }}</div>
    <div class="card-body toolbar">
      <input v-model="query" class="input" type="search" placeholder="搜索 IP、地区、运营商或 ASN" aria-label="搜索客户端">
      <Seg v-model="status" :options="statuses" label="客户端状态" />
    </div>
    <ExplorerSummary v-if="data" :items="totals" />
    <div class="card-body flush">
      <DataTable ref="table" :columns="columns" :rows="rows" row-key="ip" sort="total" :loading="loading" :note="data ? '更新于 ' + shortTime(data.at) : ''" empty="没有符合条件的客户端">
        <template #cell-ip="{ row }"><IpCell :ip="row.ip" :banned="row.banned" /></template>
        <template #cell-location="{ row }">{{ row.location }}</template>
        <template #cell-isp="{ row }">{{ row.isp }}<span v-if="row.asn" class="sub">AS{{ row.asn }}</span></template>
        <template #cell-online="{ row }"><NavLink v-if="row.online" class="tag on" to="live" :query="{ ip: row.ip }">{{ row.online }} 在线 ↗</NavLink><span v-else class="muted">0</span></template>
        <template #cell-rate="{ row }"><span v-if="row.online">↓ {{ rate(row.rd) }}<span class="sub">↑ {{ rate(row.ru) }}</span></span><span v-else class="muted">—</span></template>
        <template #cell-upload="{ row }">{{ bytes(row.upload) }}</template>
        <template #cell-download="{ row }">{{ bytes(row.download) }}</template>
        <template #cell-total="{ row }"><div class="bar-cell"><div class="bar-track"><div class="bar-fill" :style="{ width: share(row) }"></div></div><span>{{ bytes(row.total) }}</span></div></template>
        <template #cell-last_seen="{ row }">{{ ago(row.last_seen) }}</template>
        <template #cell-action="{ row }"><button class="btn sm" :class="row.banned ? '' : 'danger'" type="button" @click="toggleBan(row)">{{ row.banned ? '解除封禁' : '封禁' }}</button></template>
      </DataTable>
    </div>
  </section>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import NavLink from '../components/NavLink.vue'
import Seg from '../components/Seg.vue'
import ExplorerSummary from '../components/ExplorerSummary.vue'
import DataTable from '../components/DataTable.vue'
import IpCell from '../components/IpCell.vue'
import Icon from '../components/Icon.vue'
import { get } from '../lib/api.js'
import { bytes, rate, ago, num, shortTime } from '../lib/format.js'
import { filterClients, download, summarize } from '../lib/explorer.js'
import { useExplorerPoll } from '../lib/explorerPoll.js'
import { route } from '../lib/router.js'
import { banFlow } from '../lib/actions.js'

const { data, error, loading, load } = useExplorerPoll(async () => {
  const response = await get('api/ips')
  return { rows: response.rows.map(r => ({ ...r, rate: r.ru + r.rd })), at: Date.now() }
}, 5000)
const table = ref(null)
const query = ref(route.query.q || '')
const status = ref('')
const statuses = [
  { value: '', label: '全部' }, { value: 'online', label: '在线' },
  { value: 'offline', label: '离线' }, { value: 'banned', label: '已封禁' },
]
const columns = [
  { key: 'ip', label: 'IP 地址' }, { key: 'location', label: '地区' }, { key: 'isp', label: '运营商 / ASN' },
  { key: 'online', label: '在线', align: 'right' }, { key: 'rate', label: '当前速率', align: 'right' },
  { key: 'connections', label: '累计连接', align: 'right', format: v => (v || 0).toLocaleString('zh-CN') },
  { key: 'upload', label: '上传', align: 'right' }, { key: 'download', label: '下载', align: 'right' },
  { key: 'total', label: '总流量', align: 'right' }, { key: 'last_seen', label: '最近活动', align: 'right' },
  { key: 'action', label: '', sortable: false },
]
const rows = computed(() => filterClients(data.value?.rows || [], query.value, status.value))
const max = computed(() => rows.value.reduce((peak, row) => Math.max(peak, row.total), 1))
const share = r => (r.total ? Math.max(1, r.total * 100 / max.value) : 0) + '%'
const totals = computed(() => {
  const s = summarize(rows.value)
  return [['匹配 IP', num(s.ips)], ['在线连接', num(s.online)], ['当前速率', rate(s.ru + s.rd)], ['累计流量', bytes(s.bytes)]]
})
watch(() => route.query.q, q => { query.value = q || '' })
watch([query, status], () => table.value?.reset())
async function toggleBan(row) {
  if (await banFlow(row.ip, row.banned)) load()
}
</script>

<style scoped>
.toolbar input { flex: 1 1 240px; }
.toolbar :deep(.seg) { flex-wrap: wrap; }
</style>
