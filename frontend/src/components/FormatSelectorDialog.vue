<template>
  <t-dialog
    v-model:visible="visible"
    header="选择下载格式"
    :footer="false"
    width="min(900px, 92vw)"
    :close-on-overlay-click="true"
    class="format-dialog"
  >
    <!-- 视频信息区 -->
    <div v-if="videoInfo" class="video-info-section">
      <img
        :src="videoInfo.thumbnail"
        class="video-thumb"
        alt="缩略图"
        @error="onThumbError"
      />
      <div class="video-meta">
        <h3 class="video-title">{{ videoInfo.title }}</h3>
        <div class="video-sub">
          <UserIcon :size="14" />
          <span>{{ videoInfo.uploader }}</span>
          <ClockIcon :size="14" />
          <span>{{ formatDuration(videoInfo.duration) }}</span>
        </div>
      </div>
    </div>

    <!-- 快捷选项区 -->
    <div class="quick-section">
      <div
        v-for="opt in QUICK_FORMATS"
        :key="opt.label"
        class="quick-card"
        :class="{ active: selectedSelector === opt.selector }"
        @click="selectedSelector = opt.selector"
      >
        <component :is="iconMap[opt.icon]" :size="22" class="quick-icon" />
        <div class="quick-text">
          <div class="quick-label">{{ opt.label }}</div>
          <div class="quick-desc">{{ opt.desc }}</div>
        </div>
      </div>
    </div>

    <!-- 详细格式表格 -->
    <div class="table-section">
      <div class="table-header">
        <span class="th-id">格式ID</span>
        <span class="th-res">分辨率</span>
        <span class="th-ext">扩展名</span>
        <span class="th-size">大小</span>
        <span class="th-codec">编码</span>
        <span class="th-note">备注</span>
      </div>
      <div class="table-body">
        <div
          v-for="fmt in sortedFormats"
          :key="fmt.format_id"
          class="table-row"
          :class="{ active: selectedFormatId === fmt.format_id }"
          @click="selectFormat(fmt)"
        >
          <span class="td-id">{{ fmt.format_id }}</span>
          <span class="td-res">{{ fmt.resolution || (fmt.height ? `${fmt.height}p` : '音频') }}</span>
          <span class="td-ext">{{ fmt.ext }}</span>
          <span class="td-size">{{ formatSize(fmt) }}</span>
          <span class="td-codec">
            <span class="codec-tag" :class="{ none: fmt.vcodec === 'none' }">V:{{ fmt.vcodec === 'none' ? '-' : fmt.vcodec.slice(0, 8) }}</span>
            <span class="codec-tag" :class="{ none: fmt.acodec === 'none' }">A:{{ fmt.acodec === 'none' ? '-' : fmt.acodec.slice(0, 8) }}</span>
          </span>
          <span class="td-note">{{ fmt.note || '-' }}</span>
        </div>
        <div v-if="sortedFormats.length === 0" class="empty">暂无可用格式</div>
      </div>
    </div>

    <!-- 保存路径选择 -->
    <div class="save-path-section">
      <label class="path-label">
        <FolderIcon :size="14" />
        保存路径
      </label>
      <t-input
        v-model="savePath"
        size="small"
        placeholder="留空则使用默认下载目录"
        style="flex: 1"
      />
    </div>

    <!-- 底部操作栏 -->
    <div class="dialog-footer">
      <span class="selected-tip">
        已选择：{{ selectedSelector || selectedFormatId || '默认最佳质量' }}
      </span>
      <div class="footer-actions">
        <t-button theme="default" variant="outline" @click="visible = false">取消</t-button>
        <t-button theme="primary" :loading="downloading" @click="onDownload">
          <DownloadIcon :size="16" />
          开始下载
        </t-button>
      </div>
    </div>
  </t-dialog>
</template>

<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { MessagePlugin } from 'tdesign-vue-next'
import {
  Crown as CrownIcon,
  Monitor as MonitorIcon,
  Tablet as TabletIcon,
  Music as MusicIcon,
  User as UserIcon,
  Clock as ClockIcon,
  Download as DownloadIcon,
  Folder as FolderIcon,
} from 'lucide-vue-next'
import type { VideoInfo, FormatInfo } from '@/types'
import { useDownloadStore } from '@/stores/download'
import { useSettingsStore } from '@/stores/settings'
import { formatDuration, formatSize, QUICK_FORMATS } from '@/utils/format'

const props = defineProps<{
  modelValue: boolean
  videoInfo: VideoInfo | null
  url: string
}>()

const emit = defineEmits<{
  (e: 'update:modelValue', val: boolean): void
}>()

const downloadStore = useDownloadStore()
const settingsStore = useSettingsStore()

const visible = computed({
  get: () => props.modelValue,
  set: (v) => emit('update:modelValue', v),
})

const selectedSelector = ref('')
const selectedFormatId = ref('')
const downloading = ref(false)
const savePath = ref('')

const iconMap: Record<string, any> = {
  crown: CrownIcon,
  monitor: MonitorIcon,
  tablet: TabletIcon,
  music: MusicIcon,
}

const sortedFormats = computed<FormatInfo[]>(() => {
  if (!props.videoInfo) return []
  return [...props.videoInfo.formats].sort((a, b) => {
    // 有高度的视频格式按高度降序，音频排末尾
    const ha = a.height || 0
    const hb = b.height || 0
    return hb - ha
  })
})

// 弹窗打开时重置选择，预填全局保存路径
watch(visible, (v) => {
  if (v) {
    selectedSelector.value = 'bestvideo+bestaudio/best'
    selectedFormatId.value = ''
    downloading.value = false
    savePath.value = settingsStore.settings.save_path || ''
  }
})

function selectFormat(fmt: FormatInfo) {
  selectedFormatId.value = fmt.format_id
  selectedSelector.value = ''
}

function onThumbError(e: Event) {
  ;(e.target as HTMLImageElement).style.display = 'none'
}

async function onDownload() {
  if (!props.videoInfo) return
  const selector = selectedSelector.value || (selectedFormatId.value ? selectedFormatId.value : 'best')
  downloading.value = true
  try {
    await downloadStore.createDownload(
      props.url, selector, savePath.value || undefined,
      props.videoInfo.title, props.videoInfo.thumbnail,
    )
    MessagePlugin.success('下载任务已创建')
    visible.value = false
  } catch (e: any) {
    MessagePlugin.error(e.message || '创建下载任务失败')
  } finally {
    downloading.value = false
  }
}
</script>

<style scoped>
.video-info-section {
  display: flex;
  flex-wrap: wrap;
  gap: var(--spacing-md);
  padding-bottom: var(--spacing-md);
  border-bottom: 1px solid var(--border-color);
  margin-bottom: var(--spacing-md);
}
.video-thumb {
  width: 160px;
  height: 90px;
  object-fit: cover;
  border-radius: var(--radius-sm);
  background: var(--bg-deep);
  flex-shrink: 0;
}
.video-meta {
  flex: 1;
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 8px;
}
.video-title {
  font-size: 16px;
  font-weight: 600;
  color: var(--text-primary);
  line-height: 1.4;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.video-sub {
  display: flex;
  align-items: center;
  gap: 6px;
  color: var(--text-muted);
  font-size: 12px;
}

.quick-section {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
  gap: var(--spacing-sm);
  margin-bottom: var(--spacing-md);
}
.quick-card {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px;
  background: var(--bg-deep);
  border: 1px solid var(--border-color);
  border-radius: var(--radius-md);
  cursor: pointer;
  transition: all 0.25s ease;
}
.quick-card:hover {
  border-color: var(--brand-sky);
  transform: translateY(-2px);
}
.quick-card.active {
  border-color: var(--brand-sky);
  background: rgba(14, 165, 233, 0.1);
  box-shadow: var(--shadow-glow);
}
.quick-icon {
  color: var(--brand-sky);
  flex-shrink: 0;
}
.quick-text {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.quick-label {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-primary);
}
.quick-desc {
  font-size: 11px;
  color: var(--text-muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.table-section {
  max-height: 320px;
  overflow: auto;
  border: 1px solid var(--border-color);
  border-radius: var(--radius-md);
}
.table-header,
.table-row {
  display: grid;
  grid-template-columns: 80px 100px 70px 90px 1fr 100px;
  gap: 8px;
  padding: 10px 12px;
  align-items: center;
  min-width: 560px;
}
.table-header {
  background: var(--bg-card);
  font-size: 12px;
  color: var(--text-muted);
  font-weight: 500;
  position: sticky;
  top: 0;
  z-index: 1;
}
.table-row {
  border-top: 1px solid var(--border-color);
  cursor: pointer;
  font-size: 12px;
  transition: background 0.2s ease;
}
.table-row:hover {
  background: rgba(14, 165, 233, 0.05);
}
.table-row.active {
  background: rgba(14, 165, 233, 0.15);
}
.td-id,
.th-id {
  color: var(--text-secondary);
  font-family: monospace;
}
.codec-tag {
  display: inline-block;
  padding: 1px 5px;
  border-radius: 3px;
  background: var(--bg-card);
  color: var(--text-secondary);
  font-size: 10px;
  margin-right: 4px;
}
.codec-tag.none {
  opacity: 0.4;
}
.empty {
  padding: 40px;
  text-align: center;
  color: var(--text-muted);
}

.dialog-footer {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: var(--spacing-sm);
  padding-top: var(--spacing-md);
  margin-top: var(--spacing-md);
  border-top: 1px solid var(--border-color);
}

.save-path-section {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 0;
}
.path-label {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 12px;
  color: var(--text-secondary);
  white-space: nowrap;
  font-weight: 500;
}
.selected-tip {
  font-size: 12px;
  color: var(--text-muted);
  max-width: 400px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.footer-actions {
  display: flex;
  gap: var(--spacing-sm);
}
</style>
