<template>
  <dialog ref="dialog" class="palette" aria-label="快速查找" @click.self="dialog.close()" @close="query = ''; selected = 0">
    <div class="palette-head">
      <Icon name="search" :size="20" />
      <input ref="input" v-model="query" role="combobox" aria-autocomplete="list" aria-controls="commands"
        aria-label="搜索页面或操作" :aria-expanded="true" :aria-activedescendant="list.length ? 'cmd-' + selected : undefined"
        placeholder="搜索页面或操作…" autocomplete="off" maxlength="100"
        @keydown.down.prevent="move(1)" @keydown.up.prevent="move(-1)" @keydown.enter="run($event)" />
      <button class="icon-btn" aria-label="关闭搜索" @click="dialog.close()"><Icon name="close" /></button>
    </div>
    <div id="commands" class="commands" role="listbox" aria-label="搜索结果">
      <div v-for="(item, i) in list" :id="'cmd-' + i" :key="item.name" role="option" :aria-selected="selected === i"
        @pointermove="selected = i" @click="choose(item)">
        <Icon :name="item.icon" /><span>{{ item.title }}</span><small>{{ item.group }}</small>
      </div>
      <div v-if="!list.length" class="empty">没有匹配的页面或操作</div>
    </div>
    <footer>↑ ↓ 选择　 ↵ 打开　 Esc 关闭</footer>
  </dialog>
</template>

<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { matchingCommands } from '../lib/navigation.js'
import { go } from '../lib/router.js'
import Icon from './Icon.vue'

const props = defineProps({ routes: Array, actions: Array })
const dialog = ref(null)
const input = ref(null)
const query = ref('')
const selected = ref(0)
const list = computed(() => matchingCommands([...props.routes, ...props.actions], query.value))
watch(list, () => { selected.value = 0; reveal() })
function reveal() {
  nextTick(() => document.getElementById('cmd-' + selected.value)?.scrollIntoView({ block: 'nearest' }))
}
function move(step) {
  if (!list.value.length) return
  selected.value = (selected.value + list.value.length + step) % list.value.length
  reveal()
}
function choose(item) {
  dialog.value.close()
  if (item.run) item.run()
  else go(item.name)
}
function run(event) {
  if (event.isComposing || !list.value[selected.value]) return
  event.preventDefault()
  choose(list.value[selected.value])
}
function show() {
  dialog.value.showModal()
  input.value.focus()
  reveal()
}
defineExpose({ show })
</script>

<style scoped>
.palette { width: min(540px, calc(100vw - 24px)); margin: min(12vh,100px) auto auto; }
.palette-head, [role=option] { display:flex; align-items:center; gap:12px; }
.palette-head { padding: 14px 16px; border-bottom: 1px solid var(--border); color:var(--text-muted); }
.palette-head input { border: none; outline: none; background: none; font-size:16px; flex:1; min-width:0; color:var(--text-primary); }
.commands { padding:8px; max-height:52dvh; overflow:auto; }
[role=option] { padding:10px 14px; cursor:pointer; border-radius:8px; }
[role=option][aria-selected=true] { color:var(--accent); background:var(--accent-soft); }
small { margin-left:auto; color:var(--text-muted); }
footer { border-top:1px solid var(--border); padding:10px 18px; font-size:12px; color:var(--text-muted); }
</style>
