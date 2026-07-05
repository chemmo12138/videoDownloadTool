<template>
  <div class="home-view">
    <!-- 顶部导航栏 -->
    <header class="nav-bar glass-panel">
      <div class="nav-left">
        <img src="/logo.svg" class="nav-logo" alt="logo" />
        <span class="nav-title">Video<span class="text-gradient">Downloader</span></span>
      </div>
      <div class="nav-right">
        <t-button theme="default" variant="text" shape="square" @click="showSettings = true">
          <SettingsIcon :size="18" />
        </t-button>
        <t-button theme="default" variant="text" shape="square" @click="openGithub">
          <GithubIcon :size="18" />
        </t-button>
      </div>
    </header>

    <!-- 主内容区 -->
    <main class="main-content">
      <UrlInputBar @parsed="onParsed" />

      <DownloadList :tasks="downloadStore.tasks" />
    </main>

    <!-- 底部状态栏 -->
    <StatusBar :connected="connected" :reconnecting="reconnecting" />

    <!-- 格式选择对话框 -->
    <FormatSelectorDialog
      v-model="showFormatDialog"
      :video-info="currentVideo"
      :url="currentUrl"
    />

    <!-- 设置对话框 -->
    <SettingsDialog v-model="showSettings" />
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { MessagePlugin } from 'tdesign-vue-next'
import { Settings as SettingsIcon, Github as GithubIcon } from 'lucide-vue-next'
import UrlInputBar from '@/components/UrlInputBar.vue'
import DownloadList from '@/components/DownloadList.vue'
import StatusBar from '@/components/StatusBar.vue'
import FormatSelectorDialog from '@/components/FormatSelectorDialog.vue'
import SettingsDialog from '@/components/SettingsDialog.vue'
import { useDownloadStore } from '@/stores/download'
import { useSettingsStore } from '@/stores/settings'
import { useWebSocket } from '@/composables/useWebSocket'
import type { VideoInfo } from '@/types'

const downloadStore = useDownloadStore()
const settingsStore = useSettingsStore()

const showFormatDialog = ref(false)
const showSettings = ref(false)
const currentVideo = ref<VideoInfo | null>(null)
const currentUrl = ref('')

// WebSocket 连接，消息交给 download store 处理
const { connected, reconnecting, connect } = useWebSocket((msg) => {
  downloadStore.handleWSMessage(msg)
})

function onParsed(videoInfo: VideoInfo, url: string) {
  currentVideo.value = videoInfo
  currentUrl.value = url
  showFormatDialog.value = true
}

function openGithub() {
  window.open('https://github.com', '_blank')
}

onMounted(async () => {
  // 建立 WebSocket 连接
  connect()
  // 请求通知权限
  await downloadStore.requestNotificationPermission()
  // 加载设置
  await settingsStore.loadSettings()
  // 加载已有任务列表
  try {
    await downloadStore.loadTasks()
  } catch (e) {
    // 后端可能未启动，静默处理
    console.warn('加载任务列表失败', e)
  }
})
</script>

<style scoped>
.home-view {
  height: 100vh;
  display: flex;
  flex-direction: column;
  position: relative;
  z-index: 1;
}

/* 顶部导航栏 */
.nav-bar {
  height: 56px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 var(--spacing-lg);
  border-radius: 0;
  border-left: none;
  border-right: none;
  border-top: none;
  flex-shrink: 0;
}
.nav-left {
  display: flex;
  align-items: center;
  gap: 10px;
}
.nav-logo {
  width: 32px;
  height: 32px;
}
.nav-title {
  font-size: 20px;
  font-weight: 700;
  color: var(--text-primary);
}
.nav-right {
  display: flex;
  gap: 4px;
}

/* 主内容区 */
.main-content {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: var(--spacing-md);
  padding: var(--spacing-lg);
  min-height: 0;
  overflow: hidden;
}
</style>
