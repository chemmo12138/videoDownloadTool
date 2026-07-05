<template>
  <div class="status-bar glass-panel">
    <div class="status-left">
      <span class="stat-item">
        总计 <strong>{{ stats.total }}</strong>
      </span>
      <span class="stat-item" :style="{ color: '#06B6D4' }">
        <span class="dot" style="background: #06B6D4"></span>
        下载中 <strong>{{ stats.downloading }}</strong>
      </span>
      <span class="stat-item" :style="{ color: '#94A3B8' }">
        <span class="dot" style="background: #94A3B8"></span>
        等待 <strong>{{ stats.waiting + stats.paused }}</strong>
      </span>
      <span class="stat-item" :style="{ color: '#22C55E' }">
        <span class="dot" style="background: #22C55E"></span>
        已完成 <strong>{{ stats.completed }}</strong>
      </span>
      <span class="stat-item" :style="{ color: '#EF4444' }">
        <span class="dot" style="background: #EF4444"></span>
        失败 <strong>{{ stats.failed }}</strong>
      </span>
    </div>
    <div class="status-right">
      <span v-if="stats.downloading > 0" class="speed-item">
        <ZapIcon :size="13" />
        总速度 {{ formatSpeed(stats.totalSpeed) }}
      </span>
      <span class="ws-item">
        <span class="dot" :class="connected ? 'online' : 'offline'"></span>
        {{ connected ? '已连接' : reconnecting ? '重连中' : '未连接' }}
      </span>
      <span v-if="proxyEnabled" class="proxy-item">
        <GlobeIcon :size="13" />
        代理已启用
      </span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { Zap as ZapIcon, Globe as GlobeIcon } from 'lucide-vue-next'
import { useDownloadStore } from '@/stores/download'
import { useSettingsStore } from '@/stores/settings'
import { formatSpeed } from '@/utils/format'

defineProps<{ connected: boolean; reconnecting: boolean }>()

const downloadStore = useDownloadStore()
const settingsStore = useSettingsStore()

const stats = computed(() => downloadStore.stats)
const proxyEnabled = computed(() => settingsStore.settings.proxy.enabled)
</script>

<style scoped>
.status-bar {
  height: 36px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 var(--spacing-lg);
  font-size: 12px;
  color: var(--text-secondary);
  border-radius: 0;
  border-left: none;
  border-right: none;
  border-bottom: none;
}

.status-left,
.status-right {
  display: flex;
  align-items: center;
  gap: 20px;
}

.stat-item {
  display: flex;
  align-items: center;
  gap: 6px;
}
.stat-item strong {
  color: var(--text-primary);
  font-weight: 600;
}

.dot {
  display: inline-block;
  width: 6px;
  height: 6px;
  border-radius: 50%;
}
.dot.online {
  background: var(--color-success);
  box-shadow: 0 0 6px var(--color-success);
  animation: pulse 2s infinite;
}
.dot.offline {
  background: var(--color-error);
}

.speed-item {
  display: flex;
  align-items: center;
  gap: 4px;
  color: var(--brand-cyan);
}

.ws-item {
  display: flex;
  align-items: center;
  gap: 6px;
}

.proxy-item {
  display: flex;
  align-items: center;
  gap: 4px;
  color: var(--color-success);
}

@keyframes pulse {
  0%,
  100% {
    opacity: 1;
  }
  50% {
    opacity: 0.4;
  }
}
</style>
