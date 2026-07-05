import axios from 'axios'
import type {
  ParseResponse,
  DownloadResponse,
  TaskListResponse,
  Settings,
  DownloadTask,
} from '@/types'

/** axios 实例封装，统一拦截器与错误处理 */
const http = axios.create({
  baseURL: '/api',
  timeout: 60000,
})

// 请求拦截器
http.interceptors.request.use(
  (config) => config,
  (error) => Promise.reject(error)
)

// 响应拦截器：统一提取 data 与错误提示
http.interceptors.response.use(
  (response) => response.data,
  (error) => {
    const msg = error.response?.data?.detail || error.message || '请求失败'
    return Promise.reject(new Error(msg))
  }
)

/** 解析视频 URL */
export async function parseUrl(url: string): Promise<ParseResponse> {
  return http.post('/parse', { url })
}

/** 创建下载任务 */
export async function createDownload(
  url: string,
  formatSelector: string,
  savePath?: string,
  title?: string,
  thumbnail?: string
): Promise<DownloadResponse> {
  const body: Record<string, string> = { url, format_selector: formatSelector }
  if (savePath) body.save_path = savePath
  if (title) body.title = title
  if (thumbnail) body.thumbnail = thumbnail
  return http.post('/download', body)
}

/** 取消并删除任务 */
export async function cancelDownload(taskId: string): Promise<DownloadResponse> {
  return http.delete(`/download/${taskId}`)
}

/** 暂停任务 */
export async function pauseDownload(taskId: string): Promise<DownloadResponse> {
  return http.patch(`/download/${taskId}`, { action: 'pause' })
}

/** 恢复任务 */
export async function resumeDownload(taskId: string): Promise<DownloadResponse> {
  return http.patch(`/download/${taskId}`, { action: 'resume' })
}

/** 重试失败任务 */
export async function retryDownload(taskId: string): Promise<DownloadResponse> {
  return http.post(`/download/${taskId}/retry`)
}

/** 删除任务记录 */
export async function deleteDownload(taskId: string): Promise<{ deleted: boolean }> {
  return http.delete(`/download/${taskId}/purge`)
}

/** 获取所有任务列表 */
export async function getTasks(): Promise<TaskListResponse> {
  return http.get('/tasks')
}

/** 获取设置 */
export async function getSettings(): Promise<Settings> {
  return http.get('/settings')
}

/** 更新设置 */
export async function updateSettings(settings: Settings): Promise<Settings> {
  return http.put('/settings', settings)
}

/** 获取健康状态 */
export async function getHealth(): Promise<{ status: string; ws_connections: number }> {
  return http.get('/health')
}

export type { DownloadTask }
