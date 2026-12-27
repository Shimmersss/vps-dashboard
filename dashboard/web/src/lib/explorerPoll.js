import { onBeforeUnmount, onMounted, ref, shallowRef } from 'vue'

// One request at a time. A freeze invalidates any response already in flight.
export function useExplorerPoll(read, interval) {
  const data = shallowRef(null)
  const error = ref('')
  const paused = ref(false)
  const loading = ref(true)
  let timer, pending, generation = 0
  async function load() {
    if (paused.value || document.hidden || pending) return
    const id = ++generation
    pending = true
    try {
      const response = await read()
      if (id !== generation) return
      data.value = response
      error.value = ''
    } catch (e) {
      if (id === generation) error.value = e.message
    } finally {
      if (id === generation) {
        pending = false
        loading.value = false
      }
    }
  }
  function toggle() {
    paused.value = !paused.value
    generation++
    pending = false
    if (!paused.value) load()
  }
  onMounted(() => {
    load()
    timer = setInterval(load, interval)
    document.addEventListener('visibilitychange', load)
  })
  onBeforeUnmount(() => {
    generation++
    clearInterval(timer)
    document.removeEventListener('visibilitychange', load)
  })
  return { data, error, paused, loading, load, toggle }
}
