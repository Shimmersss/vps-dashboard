<template>
  <section class="card budget">
    <div class="card-head">
      <div>
        <h2>月流量预算</h2>
        <p title="覆盖天数只计零点已接入且各来源都有记录的日期">{{ month.start.slice(0, 7) }} · 日账覆盖 {{ month.covered }} / {{ month.elapsed }} 天</p>
      </div>
      <button v-if="!editing" type="button" class="btn sm" @click="edit">{{ budget ? '调整预算' : '设置预算' }}</button>
    </div>
    <div class="card-body">
      <form v-if="editing" class="editor" @submit.prevent="save">
        <label class="field">月预算（GiB）
          <input ref="input" v-model="draft" class="input" type="number" inputmode="decimal" min="0.01" step="any" required placeholder="如 1024" @keydown.esc="editing = false">
        </label>
        <div class="toolbar">
          <button type="submit" class="btn primary sm" :disabled="!parseBudget(draft)">保存</button>
          <button type="button" class="btn sm" @click="editing = false">取消</button>
          <button v-if="budget" type="button" class="btn sm ghost" @click="clear">清除</button>
        </div>
        <span class="muted small">只在此浏览器保存，按账号、内核和所选实例区分。预算仅用于展示。</span>
      </form>
      <template v-else>
        <div class="usage">
          <div v-if="fraction != null" class="dial" :class="{ exceeded: portion >= 1, split: !budget }">
            <svg viewBox="0 0 100 100" aria-hidden="true">
              <circle class="track" cx="50" cy="50" r="43"></circle>
              <circle v-if="fraction > 0" cx="50" cy="50" r="43" pathLength="100" :stroke-dasharray="Math.min(100, fraction * 100) + ' 100'"></circle>
            </svg>
            <b class="num">{{ percent }}<small>{{ budget ? '已用' : '下载占比' }}</small></b>
          </div>
          <div>
            <div class="muted small">本月已记录</div>
            <strong class="num">{{ used == null ? '—' : bytes(used) }}</strong>
            <div class="muted small">{{ budget ? '预算 ' + bytes(budget) : '尚未设置预算' }}</div>
          </div>
        </div>
        <div class="balance num">
          <span>预计月末</span>
          <b :class="{ risk: budget && month.projected > budget }">{{ month.projected == null ? '—' : bytes(month.projected) }}</b>
        </div>
        <div v-if="portion != null" class="balance num">
          <span>{{ used > budget ? '已超出' : '预算余额' }}</span>
          <b :class="{ risk: used > budget }">{{ bytes(Math.abs(budget - used)) }}</b>
        </div>
        <p class="muted small note">
          {{ month.projected == null ? '日账从月初持续覆盖至今，且已过至少 3 个完整自然日后，显示月末估算。' : '按本月已结束自然日的日均流量估算剩余用量，采集中断可能影响结果。' }}
        </p>
      </template>
    </div>
  </section>
</template>

<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { bytes } from '../lib/format.js'
import { toast } from '../lib/state.js'
import { parseBudget, total } from '../lib/insights.js'

const props = defineProps({ month: { type: Object, required: true }, storageKey: { type: String, required: true } })
const budget = ref(null)
const saved = ref('')
const draft = ref('')
const input = ref(null)
const editing = ref(false)
const used = computed(() => total(props.month))
const portion = computed(() => used.value == null || !budget.value ? null : used.value / budget.value)
const fraction = computed(() => budget.value ? portion.value : used.value ? props.month.download / used.value : null)
const percent = computed(() => {
  if (fraction.value > 9.99) return '>999%'
  if (fraction.value > 0 && fraction.value < 0.01) return '<1%'
  return Math.floor(fraction.value * 100) + '%'
})

watch(() => props.storageKey, key => {
  editing.value = false
  try { saved.value = localStorage.getItem(key) || '' } catch { saved.value = '' }
  budget.value = parseBudget(saved.value)
}, { immediate: true })
function edit() {
  draft.value = budget.value ? saved.value : ''
  editing.value = true
  nextTick(() => input.value?.focus())
}
function persist(value) {
  try {
    if (value == null) localStorage.removeItem(props.storageKey)
    else localStorage.setItem(props.storageKey, String(draft.value))
    saved.value = value == null ? '' : String(draft.value)
    budget.value = value
    editing.value = false
    toast(value == null ? '已清除本地预算' : '预算已保存到此浏览器', 'ok')
  } catch { toast('浏览器无法写入本地存储，预算未更改', 'error') }
}
function save() {
  const value = parseBudget(draft.value)
  if (value != null) persist(value)
}
function clear() { persist(null) }
</script>

<style scoped>
.editor { display: grid; gap: 16px; padding: 12px 0; }
.usage { display: flex; align-items: center; gap: 16px; padding: 10px 0 16px; flex-wrap: wrap; }
.usage strong { font-size: 22px; display: block; margin: 3px 0; }
.dial { width: 96px; aspect-ratio: 1; display: grid; place-items: center; color: var(--accent); }
.dial svg, .dial b { grid-area: 1 / 1; }
.dial svg { width: 100%; transform: rotate(-90deg); }
.dial b { font-size: 17px; text-align: center; }
.dial small { display: block; font-size: 10px; color: var(--text-secondary); font-weight: 500; }
.dial.split { color: var(--series-1); }
.dial.split .track { stroke: var(--series-2); }
.dial circle { fill: none; stroke: currentColor; stroke-width: 8; stroke-linecap: round; }
.dial .track { stroke: var(--surface-3); }
.balance { display: flex; justify-content: space-between; gap: 8px; padding: 7px 0; border-top: 1px solid var(--border); font-size: 13px; }
.balance span { color: var(--text-secondary); }
.note { margin: 6px 0 0; }
.exceeded, .risk { color: var(--warning-text); }
</style>
