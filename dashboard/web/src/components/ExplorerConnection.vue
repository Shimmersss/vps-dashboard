<template>
  <dialog ref="dialog" aria-labelledby="connection-title" @close="$emit('close')">
    <div class="dialog-body">
      <div class="toolbar">
        <h2 id="connection-title">连接详情</h2>
        <button class="icon-btn" type="button" aria-label="关闭详情" autofocus @click="dialog.close()"><Icon name="close" /></button>
      </div>
      <span class="small muted">采样于 {{ datetime(at) }} · 打开期间数值保持不变</span>
      <div class="target">
        <strong>{{ row.domain }}</strong>
        <span class="mono">{{ row.ip }} → {{ row.destination || row.domain }}</span>
      </div>
      <dl class="kv">
        <dt>开始时间</dt><dd>{{ datetime(row.started) }}{{ row.age == null ? '' : ' · ' + duration(row.age) }}</dd>
        <dt>协议</dt><dd class="mono">{{ row.protocol || '—' }}</dd>
        <dt>入口</dt><dd>{{ label('inbound', row.inbound) }} <span class="mono muted">{{ row.inbound }}</span></dd>
        <dt>出口</dt><dd>{{ label('outbound', row.outbound) }} <span class="mono muted">{{ row.outbound }}</span></dd>
        <dt>分流</dt><dd>{{ ruleText(row.rule_label) || '—' }}</dd>
        <dt v-if="row.rule">原始规则</dt><dd v-if="row.rule" class="mono">{{ row.rule }}</dd>
        <dt v-if="row.chain">出口链</dt><dd v-if="row.chain" class="mono">{{ row.chain }}</dd>
        <dt>下载</dt><dd class="num">{{ bytes(row.down) }} · {{ rate(row.rd) }}</dd>
        <dt>上传</dt><dd class="num">{{ bytes(row.up) }} · {{ rate(row.ru) }}</dd>
      </dl>
    </div>
    <div class="dialog-actions">
      <button class="btn sm" type="button" @click="showClient">来源详情</button>
      <button class="btn sm" type="button" @click="$emit('target', row.domain)">筛选同目标</button>
      <NavLink class="btn sm primary" to="history" :query="groupQuery(row)">同组历史</NavLink>
    </div>
  </dialog>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import Icon from './Icon.vue'
import NavLink from './NavLink.vue'
import { groupQuery } from '../lib/explorer.js'
import { bytes, datetime, duration, rate } from '../lib/format.js'
import { openIp } from '../lib/router.js'
import { label, ruleText } from '../lib/state.js'
const props = defineProps({ row: { type: Object, required: true }, at: { type: Number, required: true } })
const emit = defineEmits(['close', 'target'])
const dialog = ref(null)
onMounted(() => dialog.value.showModal())
function showClient() {
  emit('close')
  openIp(props.row.ip)
}
</script>

<style scoped>
dialog { width: min(540px, calc(100vw - 28px)); overflow-wrap: anywhere; }
.toolbar { justify-content: space-between; }
.target { display: grid; background: var(--surface-2); border-radius: 10px; gap: 4px; padding: 12px; margin: 4px 0; }
.target span { color: var(--text-secondary); }
.dialog-actions { flex-wrap: wrap; }
</style>
