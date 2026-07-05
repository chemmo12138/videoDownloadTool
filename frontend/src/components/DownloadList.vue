<template>
  <div class="download-list">
    <div class="list-header">
      <div class="header-title">
        <DownloadIcon :size="18" />
        <span>下载列表</span>
        <span class="count-badge">{{ tasks.length }}</span>
      </div>
      <div v-if="tasks.length > 0" class="header-actions">
        <t-button theme="default" variant="text" size="small" @click="onClearCompleted">
          <Trash2Icon :size="14" />
          清除已完成
        </t-button>
      </div>
    </div>

    <div v-if="tasks.length === 0" class="empty-state">
      <div class="empty-icon">
        <InboxIcon :size="48" />
      </div>
      <p class="empty-title">还没有下载任务</p>
      <p class="empty-desc">在上方输入视频 URL 开始使用</p>
    </div>

    <div v-else class="list-body">
      <DownloadCard
        v-for="task in tasks"
        :key="task.task_id"
        :task="task"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import {
  Download as DownloadIcon,
  Trash2 as Trash2Icon,
  Inbox as InboxIcon,
} from 'lucide-vue-next'
import { MessagePlugin } from 'tdesign-vue-next'
import type { DownloadTask } from '@/types'
import DownloadCard from './DownloadCard.vue'
import { useDownloadStore } from '@/stores/download'

defineProps<{ tasks: DownloadTask[] }>()

const downloadStore = useDownloadStore()

async function onClearCompleted() {
  const completed = downloadStore.tasks.filter((t) =>
    ['completed', 'failed', 'canceled'].includes(t.status)
  )
  for (const t of completed) {
    await downloadStore.deleteTask(t.task_id)
  }
  if (completed.length > 0) {
    MessagePlugin.success(`已清除 ${completed.length} 个任务`)
  }
}
</script>

<style scoped>
.download-list {
  display: flex;
  flex-direction: column;
  flex: 1;
  min-height: 0;
}

.list-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 0 var(--spacing-sm) var(--spacing-sm) var(--spacing-sm);
}
.header-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 14px;
  font-weight: 600;
  color: var(--text-primary);
}
.count-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 20px;
  height: 20px;
  padding: 0 6px;
  border-radius: 10px;
  background: var(--brand-sky);
  color: white;
  font-size: 11px;
  font-weight: 600;
}

.empty-state {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 12px;
  color: var(--text-muted);
}
.empty-icon {
  opacity: 0.3;
}
.empty-title {
  font-size: 16px;
  font-weight: 500;
  color: var(--text-secondary);
}
.empty-desc {
  font-size: 13px;
}

.list-body {
  display: flex;
  flex-direction: column;
  gap: var(--spacing-sm);
  overflow-y: auto;
  padding-right: 4px;
}
</style>
