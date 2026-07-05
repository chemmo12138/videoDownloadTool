import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { MessagePlugin, NotifyPlugin } from 'tdesign-vue-next'
import * as api from '@/api'
import type { DownloadTask, WSMessage, ProgressData, StatusData, ErrorData, CompleteData } from '@/types'

/** 下载任务状态管理 */
export const useDownloadStore = defineStore('download', () => {
  const tasks = ref<DownloadTask[]>([])

  /** 任务统计 */
  const stats = computed(() => ({
    total: tasks.value.length,
    waiting: tasks.value.filter((t) => t.status === 'waiting').length,
    downloading: tasks.value.filter((t) => t.status === 'downloading').length,
    completed: tasks.value.filter((t) => t.status === 'completed').length,
    failed: tasks.value.filter((t) => t.status === 'failed').length,
    paused: tasks.value.filter((t) => t.status === 'paused').length,
    /** 当前下载总速度 bytes/s */
    totalSpeed: tasks.value
      .filter((t) => t.status === 'downloading')
      .reduce((sum, t) => sum + t.speed, 0),
  }))

  function findTask(taskId: string): DownloadTask | undefined {
    return tasks.value.find((t) => t.task_id === taskId)
  }

  function addTask(task: DownloadTask) {
    // 已存在则更新，否则插入到顶部
    const idx = tasks.value.findIndex((t) => t.task_id === task.task_id)
    if (idx >= 0) {
      tasks.value[idx] = task
    } else {
      tasks.value.unshift(task)
    }
  }

  /** 处理 WebSocket 消息 */
  function handleWSMessage(msg: WSMessage) {
    const task = findTask(msg.task_id)
    switch (msg.type) {
      case 'progress': {
        const data = msg.data as ProgressData
        if (task) {
          task.percentage = data.percentage
          task.speed = data.speed
          task.eta = data.eta
          task.downloaded_bytes = data.downloaded_bytes
          task.total_bytes = data.total_bytes
          task.status = 'downloading'
        }
        break
      }
      case 'status': {
        const data = msg.data as StatusData
        if (task) {
          task.status = data.status
          if (data.title) task.title = data.title
          if (data.thumbnail) task.thumbnail = data.thumbnail
        }
        break
      }
      case 'error': {
        const data = msg.data as ErrorData
        if (task) {
          task.status = 'failed'
          task.error_message = data.message
        }
        MessagePlugin.error(data.message)
        break
      }
      case 'complete': {
        const data = msg.data as CompleteData
        if (task) {
          task.status = 'completed'
          task.percentage = 100
          task.speed = 0
          task.eta = 0
        }
        // 浏览器系统通知
        showNotification(task?.title || '下载任务')
        MessagePlugin.success(`下载完成：${task?.title || '任务'}`)
        break
      }
    }
  }

  /** 触发浏览器系统通知 */
  function showNotification(title: string) {
    try {
      if ('Notification' in window && Notification.permission === 'granted') {
        new Notification('下载完成', { body: title })
      }
    } catch (e) {
      console.warn('通知失败', e)
    }
  }

  /** 请求通知权限 */
  async function requestNotificationPermission() {
    try {
      if ('Notification' in window && Notification.permission === 'default') {
        await Notification.requestPermission()
      }
    } catch (e) {
      console.warn('请求通知权限失败', e)
    }
  }

  /** 创建下载任务 */
  async function createDownload(
    url: string, formatSelector: string, savePath?: string,
    title?: string, thumbnail?: string,
  ) {
    const res = await api.createDownload(url, formatSelector, savePath, title, thumbnail)
    addTask({
      task_id: res.task_id,
      url,
      title: title || '下载中...',
      thumbnail: thumbnail || '',
      status: 'waiting',
      percentage: 0,
      speed: 0,
      eta: 0,
      downloaded_bytes: 0,
      total_bytes: null,
      error_message: '',
      retry_count: 0,
    })
    return res
  }

  /** 取消任务 */
  async function cancelTask(taskId: string) {
    await api.cancelDownload(taskId)
    const task = findTask(taskId)
    if (task) task.status = 'canceled'
  }

  /** 暂停任务 */
  async function pauseTask(taskId: string) {
    await api.pauseDownload(taskId)
    const task = findTask(taskId)
    if (task) task.status = 'paused'
  }

  /** 恢复任务 */
  async function resumeTask(taskId: string) {
    await api.resumeDownload(taskId)
    const task = findTask(taskId)
    if (task) task.status = 'downloading'
  }

  /** 重试失败任务 */
  async function retryTask(taskId: string) {
    await api.retryDownload(taskId)
    const task = findTask(taskId)
    if (task) {
      task.status = 'waiting'
      task.error_message = ''
      task.percentage = 0
      task.speed = 0
      task.eta = 0
      task.downloaded_bytes = 0
      task.total_bytes = null
    }
  }

  /** 删除任务记录 */
  async function deleteTask(taskId: string) {
    await api.deleteDownload(taskId)
    tasks.value = tasks.value.filter((t) => t.task_id !== taskId)
  }

  /** 加载任务列表 */
  async function loadTasks() {
    const res = await api.getTasks()
    tasks.value = res.tasks
  }

  return {
    tasks,
    stats,
    addTask,
    findTask,
    handleWSMessage,
    requestNotificationPermission,
    createDownload,
    cancelTask,
    pauseTask,
    resumeTask,
    retryTask,
    deleteTask,
    loadTasks,
  }
})
