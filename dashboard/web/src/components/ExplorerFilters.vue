<template>
  <div class="filters">
    <div class="filters-main">
      <input v-model="model.q" class="input" type="search" maxlength="100" :aria-label="live ? '搜索连接' : '搜索历史'" :placeholder="live ? '搜索 IP、目标、规则…' : '搜索 IP、目标、协议…'">
      <select v-if="!live" v-model="model.since" class="input" aria-label="时间范围">
        <option v-for="[id, name] in windows" :key="id" :value="id">{{ name }}</option>
      </select>
      <select v-model="model.inbound" class="input" aria-label="按入口筛选">
        <option value="">全部入口</option>
        <option v-for="key in inbounds" :key="key" :value="key" :title="key">{{ label('inbound', key) }}</option>
      </select>
      <select v-model="model.outbound" class="input" aria-label="按出口筛选">
        <option value="">全部出口</option>
        <option v-for="key in outbounds" :key="key" :value="key" :title="key">{{ label('outbound', key) }}</option>
      </select>
      <div class="toolbar">
        <button class="btn sm" type="button" :aria-expanded="expanded" @click="expanded = !expanded">
          <Icon name="search" :size="14" />{{ expanded ? '收起' : '精确筛选' }}
        </button>
        <button v-if="modified" class="btn sm" type="button" @click="model = filtersFrom({}, live)">重置</button>
        <button v-if="modified && !pinned" class="btn sm" type="button" title="在当前标签页内保存筛选条件，刷新或退出后清除" @click="pin">固定筛选</button>
      </div>
    </div>

    <div v-if="expanded" class="advanced">
      <label class="field">来源 IP<input v-model.trim="model.ip" class="input" type="search" maxlength="64" placeholder="完整 IP 地址"></label>
      <label class="field">目标<input v-model.trim="model.domain" class="input" type="search" maxlength="512" placeholder="完整域名或地址"></label>
      <label class="field">协议
        <input v-model.trim="model.protocol" class="input" maxlength="100" type="search" list="explorer-protocols" placeholder="如 tcp/tls">
        <datalist id="explorer-protocols">
          <option v-for="p in protocols" :key="p" :value="p"></option>
        </datalist>
      </label>
      <label class="field">{{ live ? '单条连接总量' : '分组总量' }}
        <select v-model="model.min_bytes" class="input">
          <option :value="0">不限流量</option>
          <option v-for="n in volumes" :key="n" :value="n">≥ {{ bytes(n) }}</option>
        </select>
      </label>
      <label v-if="live" class="moving"><input v-model="model.transferring" type="checkbox"> 仅传输中</label>
    </div>
    <div v-else-if="chips.length" class="toolbar">
      <button v-for="chip in chips" :key="chip.key" type="button" class="tag chip" @click="model[chip.key] = defaults[chip.key]">
        <span>{{ chip.text }}</span><Icon name="close" :size="12" />
      </button>
    </div>

    <div v-if="pins.length" class="toolbar">
      <span class="small muted">已固定</span>
      <div v-for="(pin, index) in pins" :key="pin.name" class="saved" :class="{ selected: matches(pin) }">
        <button type="button" :title="pin.title" @click="model = { ...pin.filters }">{{ pin.name }}</button>
        <button type="button" :aria-label="'移除筛选 ' + pin.name" @click="pins.splice(index, 1)"><Icon name="close" :size="12" /></button>
      </div>
      <span class="small muted">刷新或退出后清除</span>
    </div>
  </div>
</template>

<script>
// Deliberately memory-only. Don't leave IP addresses or search terms in browser storage.
import { reactive } from 'vue'
const saved = reactive({ live: [], history: [] })
</script>

<script setup>
import { computed, ref } from 'vue'
import { bytes } from '../lib/format.js'
import { filtersFrom, windows } from '../lib/explorer.js'
import { inboundKeys, outboundTags, label } from '../lib/state.js'
import Icon from './Icon.vue'

const props = defineProps({ live: Boolean, rows: { type: Array, required: true } })
const model = defineModel({ type: Object, required: true })
const defaults = filtersFrom({}, props.live)
const expanded = ref(false)
const unique = values => [...new Set(values.filter(Boolean))]
const inbounds = computed(() => unique([...inboundKeys(), ...props.rows.map(r => r.inbound), model.value.inbound]))
const outbounds = computed(() => unique([...outboundTags(), ...props.rows.flatMap(r => props.live ? [r.outbound] : (r.outbounds || '').split(',')), model.value.outbound]))
const protocols = computed(() => unique(props.rows.map(r => r.protocol)).sort())
const volumes = computed(() => unique([1024, 1024 ** 2, 10 * 1024 ** 2, 100 * 1024 ** 2, 1024 ** 3, model.value.min_bytes]).sort((a, b) => a - b))
const captions = { ip: 'IP', domain: '目标', protocol: '协议', min_bytes: '流量', transferring: '仅传输中' }
const chips = computed(() => Object.keys(captions).filter(key => model.value[key]).map(key => {
  const value = model.value[key]
  return { key, text: captions[key] + (key === 'transferring' ? '' : key === 'min_bytes' ? ' ≥ ' + bytes(value) : ' ' + value) }
}))
const modified = computed(() => Object.keys(defaults).some(key => defaults[key] !== model.value[key]))
const pins = saved[props.live ? 'live' : 'history']
const matches = pin => Object.keys(defaults).every(key => pin.filters[key] === model.value[key])
const pinned = computed(() => pins.some(matches))
function pin() {
  let number = 1
  while (pins.some(p => p.name === '视图 ' + number)) number++
  const { q, inbound, outbound, since } = model.value
  const title = [q, inbound, outbound, ...chips.value.map(c => c.text), windows.find(([id]) => id === since)?.[1]]
    .filter(Boolean).join(' · ')
  pins.push({ name: '视图 ' + number, title, filters: { ...model.value } })
}
</script>

<style scoped>
.filters { display: grid; min-width: 0; gap: 10px; padding: 10px 18px 16px; }
.filters-main { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; min-width: 0; }
.filters-main input { flex: 1 1 200px; }
.filters-main select { max-width: 180px; }
.filters-main .input { font-size: 13px; }
.advanced { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(145px, 100%), 1fr)); gap: 10px; align-items: end; }
.advanced .input { color: var(--text-primary); width: 100%; }
.moving { font-size: 13px; min-height: 34px; display: flex; gap: 4px; align-items: center; cursor: pointer; }
.moving input { accent-color: var(--accent); }
.chip, .saved { display: inline-flex; align-items: center; max-width: 100%; cursor: pointer; gap: 5px; }
.chip span { overflow: hidden; text-overflow: ellipsis; }
.chip svg { flex: none; }
.saved { gap: 0; border-radius: 6px; background: var(--surface-2); color: var(--text-secondary); overflow: hidden; }
.saved.selected { background: var(--accent-soft); color: var(--accent); }
.saved button { display: flex; align-items: center; background: transparent; color: inherit; font-size: 12px; padding: 4px 7px; cursor: pointer; border: 0; }
.saved button:hover, .chip:hover { background: var(--surface-3); }
@media (max-width: 660px) {
  .filters-main { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .filters-main input, .filters-main .toolbar, .filters-main select:first-of-type:nth-last-of-type(3) { grid-column: 1 / -1; }
  .filters-main select { width: 100%; max-width: none; }
}
</style>
