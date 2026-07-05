import { defineStore } from 'pinia'
import { ref } from 'vue'
import { MessagePlugin } from 'tdesign-vue-next'
import * as api from '@/api'
import type { Settings, ProxyConfig } from '@/types'

/** 默认设置 */
function defaultSettings(): Settings {
  return {
    proxy: {
      enabled: false,
      proxy_type: 'http',
      host: '',
      port: 0,
      username: '',
      password: '',
    },
    save_path: '~/Downloads',
    filename_template: '%(title)s.%(ext)s',
    max_concurrent: 3,
    max_retries: 3,
    retry_interval: 2.0,
  }
}

/** 应用设置状态管理 */
export const useSettingsStore = defineStore('settings', () => {
  const settings = ref<Settings>(defaultSettings())
  const loaded = ref(false)

  /** 加载设置 */
  async function loadSettings() {
    try {
      settings.value = await api.getSettings()
      loaded.value = true
    } catch (e: any) {
      console.error('加载设置失败', e)
    }
  }

  /** 更新设置 */
  async function saveSettings(newSettings: Settings) {
    try {
      const updated = await api.updateSettings(newSettings)
      settings.value = updated
      MessagePlugin.success('设置已保存')
      return true
    } catch (e: any) {
      MessagePlugin.error(e.message || '保存设置失败')
      return false
    }
  }

  /** 重置为默认设置 */
  function resetToDefault() {
    settings.value = defaultSettings()
  }

  /** 更新代理部分 */
  function updateProxy(proxy: Partial<ProxyConfig>) {
    settings.value = {
      ...settings.value,
      proxy: { ...settings.value.proxy, ...proxy },
    }
  }

  return {
    settings,
    loaded,
    loadSettings,
    saveSettings,
    resetToDefault,
    updateProxy,
  }
})
