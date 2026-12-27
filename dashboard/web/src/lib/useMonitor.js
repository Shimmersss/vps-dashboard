import { onMounted, onBeforeUnmount, watch } from 'vue'
import { state, engineKey, refreshOverview, refreshXray } from './state.js'
import { startLive, stopLive } from './live.js'
import { go, route } from './router.js'

export function useMonitor() {
  let overviewTimer, xrayTimer
  function resume() {
    state.now = Date.now()
    if (!document.hidden) {
      refreshOverview()
      if (state.engine === 'xray') refreshXray()
    }
  }
  // Wait for the capability response. An Xray-only server never needs a sing-box
  // connection, not even for the first render or a deep link.
  watch(() => state.engineInitialized && state.engine, engine => {
    if (engine && state.overview.xray?.enabled && state.overview.singbox_enabled !== false) {
      try { sessionStorage.setItem(engineKey(), engine) } catch { /* storage disabled */ }
    }
    route.ip = ''
    stopLive()
    if (engine === 'xray') refreshXray()
    else if (engine === 'singbox' && state.overview?.singbox_enabled !== false) startLive()
  }, { immediate: true })
  onMounted(() => {
    refreshOverview().then(o => {
      if (o && !o.xray?.enabled && o.features?.management && !o.topology?.inbounds?.length && !location.hash) {
        go('manage', {}, { replace: true })
      }
    })
    overviewTimer = setInterval(() => { if (!document.hidden) refreshOverview() }, 15000)
    xrayTimer = setInterval(() => {
      state.now = Date.now()
      if (state.engine === 'xray' && !document.hidden) refreshXray()
    }, 2000)
    document.addEventListener('visibilitychange', resume)
  })
  onBeforeUnmount(() => {
    clearInterval(overviewTimer)
    clearInterval(xrayTimer)
    document.removeEventListener('visibilitychange', resume)
    stopLive()
  })
}
