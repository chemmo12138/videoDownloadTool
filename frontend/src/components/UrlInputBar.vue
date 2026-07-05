<template>
  <div class="url-input-bar glass-panel">
    <div class="input-row">
      <div class="url-input-wrap">
        <LinkIcon class="url-icon" :size="18" />
        <input
          ref="inputRef"
          v-model="url"
          class="url-input"
          type="text"
          placeholder="输入视频 URL，支持 YouTube / Bilibili / 抖音 等 1000+ 网站"
          spellcheck="false"
          @paste="onPaste"
          @keyup.enter="onParse"
          @dragover.prevent="onDragOver"
          @drop.prevent="onDrop"
          @dragleave="onDragLeave"
        />
      </div>
      <button class="parse-btn btn-gradient" :disabled="loading || !url.trim()" @click="onParse">
        <Loader2Icon v-if="loading" class="spin" :size="18" />
        <SearchIcon v-else :size="18" />
        <span>{{ loading ? '解析中' : '解析' }}</span>
      </button>
      <t-button theme="default" variant="outline" @click="toggleBatch">
        <ListPlusIcon :size="16" />
        <span>批量</span>
      </t-button>
    </div>

    <!-- 批量输入区 -->
    <transition name="fade">
      <div v-if="showBatch" class="batch-area">
        <textarea
          v-model="batchText"
          class="batch-input"
          placeholder="每行一个视频 URL，批量解析下载"
          rows="4"
        />
        <div class="batch-actions">
          <span class="batch-count">共 {{ batchUrls.length }} 个链接</span>
          <t-button theme="primary" :disabled="batchUrls.length === 0" @click="onBatchDownload">
            <DownloadIcon :size="16" />
            批量下载
          </t-button>
        </div>
      </div>
    </transition>
  </div>
</template>

<script setup lang="ts">
import { ref, computed } from 'vue'
import { MessagePlugin } from 'tdesign-vue-next'
import {
  Search as SearchIcon,
  Link2 as LinkIcon,
  Loader2 as Loader2Icon,
  ListPlus as ListPlusIcon,
  Download as DownloadIcon,
} from 'lucide-vue-next'
import * as api from '@/api'
import { useDownloadStore } from '@/stores/download'
import type { VideoInfo } from '@/types'

const emit = defineEmits<{
  (e: 'parsed', videoInfo: VideoInfo, url: string): void
}>()

const downloadStore = useDownloadStore()

const url = ref('')
const loading = ref(false)
const showBatch = ref(false)
const batchText = ref('')
const inputRef = ref<HTMLInputElement | null>(null)
const dragActive = ref(false)

const batchUrls = computed(() =>
  batchText.value
    .split('\n')
    .map((s) => s.trim())
    .filter((s) => s && (s.startsWith('http://') || s.startsWith('https://')))
)

async function onParse() {
  const u = url.value.trim()
  if (!u) {
    MessagePlugin.warning('请输入视频 URL')
    return
  }
  if (!/^https?:\/\//.test(u)) {
    MessagePlugin.warning('URL 必须以 http:// 或 https:// 开头')
    return
  }

  loading.value = true
  try {
    const res = await api.parseUrl(u)
    emit('parsed', res.video_info, u)
  } catch (e: any) {
    MessagePlugin.error(e.message || '解析失败，请检查 URL 或网络')
  } finally {
    loading.value = false
  }
}

function onPaste(e: ClipboardEvent) {
  // 自动去空格
  const text = e.clipboardData?.getData('text') || ''
  if (text) {
    e.preventDefault()
    url.value = text.trim()
  }
}

function toggleBatch() {
  showBatch.value = !showBatch.value
}

async function onBatchDownload() {
  if (batchUrls.value.length === 0) {
    MessagePlugin.warning('请输入有效的视频 URL')
    return
  }
  let success = 0
  for (const u of batchUrls.value) {
    try {
      await downloadStore.createDownload(u, 'bestvideo+bestaudio/best')
      success++
    } catch (e) {
      console.error('批量下载失败', u, e)
    }
  }
  MessagePlugin.success(`已添加 ${success} 个下载任务`)
  batchText.value = ''
  showBatch.value = false
}

function onDragOver() {
  dragActive.value = true
}
function onDragLeave() {
  dragActive.value = false
}
function onDrop(e: DragEvent) {
  dragActive.value = false
  const text = e.dataTransfer?.getData('text/plain') || ''
  if (text) {
    url.value = text.trim()
    onParse()
  }
}
</script>

<style scoped>
.url-input-bar {
  padding: var(--spacing-lg);
  display: flex;
  flex-direction: column;
  gap: var(--spacing-md);
}

.input-row {
  display: flex;
  gap: var(--spacing-sm);
  align-items: center;
}

.url-input-wrap {
  flex: 1;
  position: relative;
  display: flex;
  align-items: center;
}

.url-icon {
  position: absolute;
  left: 14px;
  color: var(--text-muted);
  pointer-events: none;
}

.url-input {
  width: 100%;
  height: 44px;
  padding: 0 16px 0 42px;
  background: var(--bg-deep);
  border: 1px solid var(--border-color);
  border-radius: var(--radius-md);
  color: var(--text-primary);
  font-size: 14px;
  outline: none;
  transition: all 0.25s ease;
}
.url-input::placeholder {
  color: var(--text-muted);
}
.url-input:focus {
  border-color: var(--brand-sky);
  box-shadow: 0 0 0 3px rgba(14, 165, 233, 0.15);
}

.parse-btn {
  height: 44px;
  padding: 0 24px;
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 14px;
  font-weight: 600;
  border-radius: var(--radius-md);
  cursor: pointer;
  white-space: nowrap;
}

.batch-area {
  display: flex;
  flex-direction: column;
  gap: var(--spacing-sm);
}

.batch-input {
  width: 100%;
  padding: 12px 16px;
  background: var(--bg-deep);
  border: 1px solid var(--border-color);
  border-radius: var(--radius-md);
  color: var(--text-primary);
  font-size: 13px;
  resize: vertical;
  outline: none;
  font-family: inherit;
}
.batch-input:focus {
  border-color: var(--brand-sky);
}

.batch-actions {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.batch-count {
  color: var(--text-muted);
  font-size: 12px;
}

.spin {
  animation: spin 1s linear infinite;
}
@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}
</style>
