<template>
  <aside class="sidebar" aria-label="主导航">
    <div class="brand">
      <span class="brand-mark"><svg viewBox="0 0 32 32" width="24" height="24" aria-hidden="true">
        <path d="M4 17h5l4-11 6 20 4-11h5" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" />
      </svg></span>
      <span class="brand-name" :title="title">{{ title }}<small>VPS DASHBOARD　v{{ state.overview?.version || '3' }}</small></span>
      <button type="button" class="icon-btn only-mobile" aria-label="收起导航" @click="$emit('close')"><Icon name="close" /></button>
    </div>
    <button type="button" class="quick-find" title="快速查找 (⌘ / Ctrl + K)" aria-label="快速查找" @click="$emit('search')">
      <Icon name="search" /><span>快速查找</span><kbd>{{ shortcut }} K</kbd>
    </button>
    <div class="nav-scroll">
      <nav v-for="group in groups" :key="group.name" class="nav-group" :aria-label="group.name">
        <span>{{ group.name }}</span>
        <NavLink v-for="r in group.routes" :key="r.name" :to="r.name" class="nav-item" :title="r.title"
          :aria-label="r.title" :class="{ active: route.name === r.name }" :aria-current="route.name === r.name ? 'page' : null"
          @navigate="$emit('close')">
          <Icon :name="r.icon" :size="17" /><span class="item-label">{{ r.title }}</span>
          <span v-if="r.name === 'alerts' && unread" class="count">{{ unread }}</span>
        </NavLink>
      </nav>
    </div>
    <div class="sidebar-foot">
      <div class="avatar" :title="state.overview?.user">{{ state.overview?.user?.slice(0,1).toUpperCase() }}</div>
      <span class="user-label">{{ state.overview?.user }}<small>{{ state.overview?.timezone }}</small></span>
      <button class="icon-btn" aria-label="退出登录" title="退出登录" type="button" @click="$emit('logout')"><Icon name="logout" /></button>
    </div>
  </aside>
</template>

<script setup>
import { computed } from 'vue'
import { route } from '../lib/router.js'
import { state } from '../lib/state.js'
import NavLink from './NavLink.vue'
import Icon from './Icon.vue'

const props = defineProps({ routes: Array, title: String, unread: Number })
defineEmits(['close', 'search', 'logout'])
const shortcut = /Mac|iPhone|iPad/.test(navigator.platform) ? '⌘' : 'Ctrl'
const groups = computed(() => [...new Set(props.routes.map(r => r.group))]
  .map(name => ({ name, routes: props.routes.filter(r => r.group === name) })))
</script>
