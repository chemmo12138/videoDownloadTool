<template>
  <div class="download-card glass-panel" :class="{ failed: task.status === 'failed' }">
    <div class="card-body">
      <!-- 左侧缩略图 -->
      <div class="thumb-wrap">
        <img
          v-if="task.thumbnail"
          :src="task.thumbnail"
          class="thumb"
          alt="缩略图"
          @error="onThumbError"
        />
        <div v-else class="thumb-placeholder">
          <VideoIcon :size="24" />
        </div>
        <div class="status-badge" :style="{ background: statusColor(task.status) }">
          <component :is="statusIcon" :size="12" />
        </div>
      </div>

      <!-- 中间信息 -->
      <div class="info-area">
        <div class="title-row">
          <span class="title" :title="task.title">{{ task.title || task.url }}</span>
          <span class="status-text" :style="{ color: statusColor(task.status) }">
            {{ statusLabel(task.status) }}
          </span>
        </div>

        <!-- 进度条 -->
        <div class="progress-area">
          <div class="progress-bar">
            <div
              class="progress-fill"
              :style="{ width: `${task.percentage}%`, background: progressBarColor }"
            ></div>
          </div>
          <span class="percentage">{{ task.percentage.toFixed(1) }}%</span>
        </div>

        <!-- 详情行 -->
        <div class="detail-row">
          <template v-if="task.status === 'downloading'">
            <span><ZapIcon :size="12" /> {{ formatSpeed(task.speed) }}</span>
            <span><TimerIcon :size="12" /> {{ formatEta(task.eta) }}</span>
            <span><HardDriveIcon :size="12" /> {{ formatBytes(task.downloaded_bytes) }} / {{ formatBytes(task.total_bytes) }}</span>
          </template>
          <template v-else-if="task.status === 'completed'">
            <span><CheckCircleIcon :size="12" /> 下载完成</span>
            <span><HardDriveIcon :size="12" /> {{ formatBytes(task.total_bytes || task.downloaded_bytes) }}</span>
          </template>
          <template v-else-if="task.status === 'failed'">
            <span class="error-msg"><AlertCircleIcon :size="12" /> {{ task.error_message || '下载失败' }}</span>
          </template>
          <template v-else-if="task.status === 'paused'">
            <span><PauseCircleIcon :size="12" /> 已暂停</span>
            <span><HardDriveIcon :size="12" /> {{ formatBytes(task.downloaded_bytes) }}</span>
          </template>
          <template v-else>
            <span><ClockIcon :size="12" /> {{ statusLabel(task.status) }}</span>
          </template>
          <span v-if="task.retry_count > 0" class="retry-tag">重试 {{ task.retry_count }} 次</span>
        </div>
      </div>

      <!-- 右侧操作 -->
      <div class="actions">
        <button
          v-if="task.status === 'downloading'"
          class="action-btn"
          title="暂停"
          @click="onPause"
        >
          <PauseIcon :size="16" />
        </button>
        <button
          v-if="task.status === 'paused'"
          class="action-btn"
          title="继续"
          @click="onResume"
        >
          <PlayIcon :size="16" />
        </button>
        <button
          v-if="task.status === 'failed'"
          class="action-btn"
          title="重试"
          @click="onRetry"
        >
          <RotateCwIcon :size="16" />
        </button>
        <button
          v-if="!['completed', 'canceled'].includes(task.status)"
          class="action-btn danger"
          title="取消"
          @click="onCancel"
        >
          <XIcon :size="16" />
        </button>
        <button
          v-if="['completed', 'failed', 'canceled'].includes(task.status)"
          class="action-btn"
          title="删除"
          @click="onDelete"
        >
          <Trash2Icon :size="16" />
        </button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { MessagePlugin } from 'tdesign-vue-next'
import {
  Video as VideoIcon,
  Zap as ZapIcon,
  Timer as TimerIcon,
  HardDrive as HardDriveIcon,
  CheckCircle as CheckCircleIcon,
  AlertCircle as AlertCircleIcon,
  PauseCircle as PauseCircleIcon,
  Pause as PauseIcon,
  Play as PlayIcon,
  RotateCw as RotateCwIcon,
  X as XIcon,
  Trash2 as Trash2Icon,
  Clock as ClockIcon,
  Loader as LoaderIcon,
} from 'lucide-vue-next'
import type { DownloadTask } from '@/types'
import { useDownloadStore } from '@/stores/download'
import { formatBytes, formatSpeed, formatEta, statusLabel, statusColor } from '@/utils/format'

const props = defineProps<{ task: DownloadTask }>()
const downloadStore = useDownloadStore()

const statusIcon = computed(() => {
  const map: Record<string, any> = {
    waiting: ClockIcon,
    parsing: LoaderIcon,
    downloading: LoaderIcon,
    paused: PauseCircleIcon,
    completed: CheckCircleIcon,
    failed: AlertCircleIcon,
    canceled: XIcon,
    retrying: RotateCwIcon,
  }
  return map[props.task.status] || ClockIcon
})

const progressBarColor = computed(() => {
  if (props.task.status === 'completed') return 'linear-gradient(90deg, #22C55E, #16A34A)'
  if (props.task.status === 'failed') return 'linear-gradient(90deg, #EF4444, #DC2626)'
  if (props.task.status === 'paused') return 'linear-gradient(90deg, #F59E0B, #D97706)'
  return 'linear-gradient(90deg, #0EA5E9, #06B6D4)'
})

function onThumbError(e: Event) {
  ;(e.target as HTMLImageElement).style.display = 'none'
}

async function onPause() {
  try {
    await downloadStore.pauseTask(props.task.task_id)
  } catch (e: any) {
    MessagePlugin.error(e.message || '暂停失败')
  }
}

async function onResume() {
  try {
    await downloadStore.resumeTask(props.task.task_id)
  } catch (e: any) {
    MessagePlugin.error(e.message || '恢复失败')
  }
}

async function onRetry() {
  try {
    await downloadStore.retryTask(props.task.task_id)
    MessagePlugin.success('已重新加入下载队列')
  } catch (e: any) {
    MessagePlugin.error(e.message || '重试失败')
  }
}

async function onCancel() {
  try {
    await downloadStore.cancelTask(props.task.task_id)
  } catch (e: any) {
    MessagePlugin.error(e.message || '取消失败')
  }
}

async function onDelete() {
  try {
    await downloadStore.deleteTask(props.task.task_id)
  } catch (e: any) {
    MessagePlugin.error(e.message || '删除失败')
  }
}
</script>

<style scoped>
.download-card {
  padding: var(--spacing-md);
  transition: all 0.25s ease;
  border-left: 3px solid transparent;
}
.download-card:hover {
  transform: translateY(-2px);
  box-shadow: var(--shadow-hover);
}
.download-card.failed {
  border-left-color: var(--color-error);
}

.card-body {
  display: flex;
  gap: var(--spacing-md);
  align-items: center;
}

.thumb-wrap {
  position: relative;
  flex-shrink: 0;
}
.thumb,
.thumb-placeholder {
  width: 120px;
  height: 68px;
  border-radius: var(--radius-sm);
  object-fit: cover;
  background: var(--bg-deep);
}
.thumb-placeholder {
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--text-muted);
}
.status-badge {
  position: absolute;
  bottom: -4px;
  right: -4px;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  color: white;
  border: 2px solid var(--bg-base);
}
.status-badge :deep(svg.spin) {
  animation: spin 1s linear infinite;
}

.info-area {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.title-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
}
.title {
  font-size: 13px;
  font-weight: 500;
  color: var(--text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  flex: 1;
}
.status-text {
  font-size: 12px;
  font-weight: 600;
  flex-shrink: 0;
}

.progress-area {
  display: flex;
  align-items: center;
  gap: 8px;
}
.progress-bar {
  flex: 1;
  height: 6px;
  background: var(--bg-deep);
  border-radius: 3px;
  overflow: hidden;
}
.progress-fill {
  height: 100%;
  border-radius: 3px;
  transition: width 0.3s ease;
}
.percentage {
  font-size: 12px;
  color: var(--text-secondary);
  font-weight: 600;
  min-width: 48px;
  text-align: right;
}

.detail-row {
  display: flex;
  gap: 16px;
  font-size: 11px;
  color: var(--text-muted);
}
.detail-row span {
  display: flex;
  align-items: center;
  gap: 4px;
}
.error-msg {
  color: var(--color-error) !important;
}
.retry-tag {
  color: var(--color-warning) !important;
}

.actions {
  display: flex;
  gap: 6px;
  flex-shrink: 0;
}
.action-btn {
  width: 32px;
  height: 32px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-color);
  background: var(--bg-deep);
  color: var(--text-secondary);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.2s ease;
}
.action-btn:hover {
  border-color: var(--brand-sky);
  color: var(--brand-sky);
}
.action-btn.danger:hover {
  border-color: var(--color-error);
  color: var(--color-error);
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
