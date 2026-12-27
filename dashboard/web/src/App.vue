<template>
  <div class="shell" :class="{ compact: collapsed }">
    <Sidebar v-if="!mobile" v-bind="sidebarProps" @search="openSearch" @logout="logout" />
    <dialog v-else ref="menu" class="mobile-menu" aria-label="导航菜单" @click.self="menu.close()">
      <Sidebar v-bind="sidebarProps" @close="menu.close()" @search="openSearch" @logout="logout" />
    </dialog>
    <div class="main">
      <header class="topbar">
        <button class="icon-btn" type="button" :aria-label="mobile ? '打开导航' : collapsed ? '展开导航' : '折叠导航'"
          @click="mobile ? menu.showModal() : toggleSidebar()"><Icon :name="mobile ? 'menu' : 'panel'" :size="18" /></button>
        <h1>{{ current.title }}</h1>
        <span class="pill" :class="health.kind" :title="health.notice || health.text" role="status"><i></i>{{ health.text }}</span>
        <span class="spacer"></span>
        <div v-if="dual" class="engine-picker">
          <select v-model="state.engine" class="input" aria-label="监控来源">
            <option value="xray">Xray</option><option value="singbox">sing-box</option>
          </select>
        </div>
        <span v-else class="small muted engine-label">{{ state.engine === 'xray' ? 'Xray' : 'sing-box' }}</span>
        <button v-if="mobile" class="icon-btn" aria-label="快速查找" @click="openSearch"><Icon name="search" /></button>
        <button class="icon-btn refresh" :disabled="refreshing" type="button" aria-label="刷新数据" title="刷新数据" @click="reload"><Icon name="refresh" :size="18" /></button>
        <button class="icon-btn" type="button" :aria-label="themeAction" :title="themeAction" @click="toggleTheme"><Icon :name="themeIcon" :size="18" /></button>
        <NavLink to="alerts" class="icon-btn bell" :aria-label="'告警，' + unread + ' 条未读'" title="告警"><Icon name="alerts" :size="18" /><i v-if="unread"></i></NavLink>
      </header>
      <main class="content">
        <div v-if="state.overviewError" class="notice bad" role="alert">
          <Icon name="warn" /><span>{{ state.overview ? '概览更新失败，保留上次数据。' : '无法加载面板。' }}{{ state.overviewError }}</span>
          <button type="button" class="btn sm" @click="reload">重试</button>
        </div>
        <div v-if="notice" class="notice" :class="notice.kind"><Icon name="warn" /><span>{{ notice.text }}</span></div>
        <component v-if="state.engineInitialized" :is="views[current.view]" :section="current.name"
          :key="[state.engine, current.name, reloadKey, JSON.stringify(route.query)].join('/')" />
        <div v-else-if="!state.overviewError" class="loading" role="status">正在读取监控数据…</div>
      </main>
    </div>
    <CommandPalette ref="palette" :routes="routes" :actions="actions" />
    <IpDrawer v-if="route.ip && state.engine === 'singbox'" :ip="route.ip" />
    <ConfirmDialog />
    <div class="toasts" role="status" aria-live="polite">
      <div v-for="t in state.toasts" :key="t.id" class="toast" :class="t.kind">{{ t.message }}</div>
    </div>
  </div>
</template>

<script setup>
import { computed, defineAsyncComponent, onMounted, onBeforeUnmount, ref, watch } from 'vue'
import Icon from './components/Icon.vue'
import CommandPalette from './components/CommandPalette.vue'
import Sidebar from './components/Sidebar.vue'
import ConfirmDialog from './components/ConfirmDialog.vue'
import IpDrawer from './components/IpDrawer.vue'
import NavLink from './components/NavLink.vue'
import Overview from './views/Overview.vue'
import { route, go } from './lib/router.js'
import { availableRoutes } from './lib/navigation.js'
import { state, refreshOverview, refreshXray, toast } from './lib/state.js'
import { useMonitor } from './lib/useMonitor.js'
import { engineStatus } from './lib/engines.js'
import { toggleTheme } from './lib/theme.js'
import { BASE, post } from './lib/api.js'

const lazy = defineAsyncComponent
const views = {
  rules: lazy(() => import('./views/Rules.vue')),
  manage: lazy(() => import('./views/Manage.vue')),
  xrayMain: lazy(() => import('./views/XrayMain.vue')),
  overview: Overview,
  host: lazy(() => import('./views/Host.vue')),
  insights: lazy(() => import('./views/Insights.vue')),
  reliability: lazy(() => import('./views/Reliability.vue')),
  live: lazy(() => import('./views/Live.vue')),
  topology: lazy(() => import('./views/Topology.vue')),
  map: lazy(() => import('./views/GeoMap.vue')),
  network: lazy(() => import('./views/Network.vue')),
  clients: lazy(() => import('./views/Clients.vue')),
  history: lazy(() => import('./views/History.vue')),
  daily: lazy(() => import('./views/Daily.vue')),
  exits: lazy(() => import('./views/Exits.vue')),
  bans: lazy(() => import('./views/Bans.vue')),
  alerts: lazy(() => import('./views/Alerts.vue')),
  security: lazy(() => import('./views/Security.vue')),
  system: lazy(() => import('./views/System.vue')),
}
const routes = computed(() => availableRoutes(state.engine, state.overview?.features, state.xray?.node_only))
const current = computed(() => routes.value.find(r => r.name === route.name) || routes.value[0])
const title = computed(() => state.overview?.title || '网络节点监控')
const dual = computed(() => state.overview?.xray?.enabled && state.overview?.singbox_enabled !== false)
const unread = computed(() => state.engine === 'xray' ? state.overview?.alerts_xray || 0 : state.overview?.alerts || 0)
const sidebarProps = computed(() => ({ routes: routes.value, unread: unread.value, title: title.value }))
const health = computed(() => engineStatus(state.engine, state.overview, state.xray, state.xrayError, state.link, state.now))
const notice = computed(() => {
  const o = state.overview
  if (state.engine === 'singbox' && o?.features?.management && !o.topology?.inbounds?.length) return { kind: 'warn', text: '尚未连接节点，请到服务器管理中选择 sing-box 或 Xray 安装。' }
  return health.value.notice ? { kind: health.value.kind, text: health.value.notice } : null
})
const reloadKey = ref(0)
const refreshing = ref(false)
const media = matchMedia('(max-width: 860px)')
const mobile = ref(media.matches)
const collapsed = ref(false)
try { collapsed.value = localStorage.getItem('joysol-compact') === '1' } catch { /* private mode */ }
const palette = ref(null)
const menu = ref(null)
const themeAction = computed(() => state.theme === 'dark' ? '切换浅色' : '切换深色')
const themeIcon = computed(() => state.theme === 'dark' ? 'sun' : 'moon')
const actions = computed(() => [
  { name: 'theme', title: themeAction.value, group: '操作', icon: themeIcon.value, keywords: '主题', run: toggleTheme },
  { name: 'reload', title: '刷新数据', group: '操作', icon: 'refresh', run: reload },
  ...(dual.value ? [{ name: 'engine', title: '切换到 ' + (state.engine === 'xray' ? 'sing-box' : 'Xray'), group: '操作',
    icon: 'transfer', run: () => { state.engine = state.engine === 'xray' ? 'singbox' : 'xray' } }] : []),
])

useMonitor()
watch([title, current], () => { document.title = current.value.title + ' · ' + title.value }, { immediate: true })
watch([current, () => route.name, () => state.engineInitialized], () => {
  if (state.engineInitialized && current.value.name !== route.name) go('overview', {}, { replace: true })
})
watch(() => route.name, () => { menu.value?.close(); window.scrollTo(0, 0) })
function setMobile() { mobile.value = media.matches }
function toggleSidebar() {
  collapsed.value = !collapsed.value
  try { localStorage.setItem('joysol-compact', collapsed.value ? '1' : '0') } catch { /* private mode */ }
}
function openSearch() { menu.value?.close(); palette.value.show() }
function shortcuts(e) {
  if (e.isComposing || e.defaultPrevented || document.querySelector('dialog[open]') || route.ip) return
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); openSearch() }
}
onMounted(() => { media.addEventListener('change', setMobile); window.addEventListener('keydown', shortcuts) })
onBeforeUnmount(() => { media.removeEventListener('change', setMobile); window.removeEventListener('keydown', shortcuts) })
async function reload() {
  if (refreshing.value) return
  refreshing.value = true
  await Promise.all([refreshOverview(), state.engine === 'xray' && refreshXray()])
  reloadKey.value++
  refreshing.value = false
}
async function logout() {
  try { await post('logout'); location.href = BASE + '/login' } catch (e) { toast(e.message, 'error') }
}
</script>
