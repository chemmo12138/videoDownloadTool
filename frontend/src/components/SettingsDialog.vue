<template>
  <t-dialog
    v-model:visible="visible"
    header="设置"
    :footer="false"
    width="560px"
    :close-on-overlay-click="true"
  >
    <div class="settings-content">
      <!-- 代理设置区 -->
      <div class="section">
        <div class="section-title">
          <GlobeIcon :size="16" />
          <span>代理设置</span>
          <t-switch v-model="form.proxy.enabled" size="small" />
        </div>
        <div class="section-body" :class="{ disabled: !form.proxy.enabled }">
          <div class="form-row">
            <label>代理类型</label>
            <t-select v-model="form.proxy.proxy_type" size="small" style="width: 120px">
              <t-option value="http" label="HTTP" />
              <t-option value="socks5" label="SOCKS5" />
            </t-select>
            <label>主机地址</label>
            <t-input v-model="form.proxy.host" size="small" placeholder="127.0.0.1" style="flex: 1" />
            <label>端口</label>
            <t-input-number
              v-model="form.proxy.port"
              size="small"
              :min="0"
              :max="65535"
              style="width: 100px"
            />
          </div>
          <div class="form-row">
            <label>用户名</label>
            <t-input v-model="form.proxy.username" size="small" placeholder="可选" style="flex: 1" />
            <label>密码</label>
            <t-input
              v-model="form.proxy.password"
              size="small"
              type="password"
              placeholder="可选"
              style="flex: 1"
            />
          </div>
        </div>
      </div>

      <!-- 下载设置区 -->
      <div class="section">
        <div class="section-title">
          <FolderIcon :size="16" />
          <span>下载设置</span>
        </div>
        <div class="section-body">
          <div class="form-row">
            <label>保存路径</label>
            <t-input v-model="form.save_path" size="small" placeholder="~/Downloads" style="flex: 1" />
          </div>
          <div class="form-row">
            <label>文件名模板</label>
            <t-input v-model="form.filename_template" size="small" placeholder="%(title)s.%(ext)s" style="flex: 1" />
          </div>
          <div class="form-row">
            <label>最大并发数</label>
            <div class="slider-wrap">
              <t-slider v-model="form.max_concurrent" :min="1" :max="10" />
              <span class="slider-value">{{ form.max_concurrent }}</span>
            </div>
          </div>
          <div class="form-row">
            <label>最大重试次数</label>
            <t-input-number v-model="form.max_retries" size="small" :min="0" :max="10" style="width: 120px" />
            <label>重试间隔(秒)</label>
            <t-input-number v-model="form.retry_interval" size="small" :min="0" :max="60" :step="0.5" style="width: 120px" />
          </div>
        </div>
      </div>

      <!-- 底部操作栏 -->
      <div class="dialog-footer">
        <t-button theme="default" variant="outline" @click="onReset">恢复默认</t-button>
        <div class="footer-right">
          <t-button theme="default" variant="outline" @click="visible = false">取消</t-button>
          <t-button theme="primary" :loading="saving" @click="onSave">保存设置</t-button>
        </div>
      </div>
    </div>
  </t-dialog>
</template>

<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { MessagePlugin } from 'tdesign-vue-next'
import { Globe as GlobeIcon, Folder as FolderIcon } from 'lucide-vue-next'
import { useSettingsStore } from '@/stores/settings'
import type { Settings } from '@/types'

const props = defineProps<{ modelValue: boolean }>()
const emit = defineEmits<{ (e: 'update:modelValue', v: boolean): void }>()

const settingsStore = useSettingsStore()

const visible = computed({
  get: () => props.modelValue,
  set: (v) => emit('update:modelValue', v),
})

const form = ref<Settings>(JSON.parse(JSON.stringify(settingsStore.settings)))
const saving = ref(false)

// 弹窗打开时同步最新设置
watch(visible, (v) => {
  if (v) {
    form.value = JSON.parse(JSON.stringify(settingsStore.settings))
  }
})

function onReset() {
  settingsStore.resetToDefault()
  form.value = JSON.parse(JSON.stringify(settingsStore.settings))
  MessagePlugin.info('已恢复默认设置（需点击保存生效）')
}

async function onSave() {
  saving.value = true
  try {
    const ok = await settingsStore.saveSettings(form.value)
    if (ok) {
      visible.value = false
    }
  } finally {
    saving.value = false
  }
}
</script>

<style scoped>
.settings-content {
  display: flex;
  flex-direction: column;
  gap: var(--spacing-md);
}

.section {
  border: 1px solid var(--border-color);
  border-radius: var(--radius-md);
  overflow: hidden;
}
.section-title {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 12px 16px;
  background: var(--bg-card);
  font-size: 13px;
  font-weight: 600;
  color: var(--text-primary);
}
.section-title span {
  flex: 1;
}
.section-body {
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.section-body.disabled {
  opacity: 0.4;
  pointer-events: none;
}

.form-row {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}
.form-row label {
  font-size: 12px;
  color: var(--text-secondary);
  white-space: nowrap;
  min-width: 70px;
}

.slider-wrap {
  flex: 1;
  display: flex;
  align-items: center;
  gap: 12px;
}
.slider-value {
  font-size: 13px;
  color: var(--brand-sky);
  font-weight: 600;
  min-width: 24px;
}

.dialog-footer {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding-top: var(--spacing-md);
  border-top: 1px solid var(--border-color);
}
.footer-right {
  display: flex;
  gap: var(--spacing-sm);
}
</style>
