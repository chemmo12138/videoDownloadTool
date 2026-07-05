/** TypeScript 类型定义 - 与后端 Pydantic 模型对齐 */

export type TaskStatus =
  | 'waiting'
  | 'parsing'
  | 'downloading'
  | 'paused'
  | 'completed'
  | 'failed'
  | 'canceled'
  | 'retrying'

export type WSMessageType = 'progress' | 'status' | 'error' | 'complete'

export interface FormatInfo {
  format_id: string
  ext: string
  resolution: string
  height: number | null
  fps: number | null
  vcodec: string
  acodec: string
  filesize: number | null
  filesize_approx: number | null
  tbr: number | null
  note: string
}

export interface VideoInfo {
  title: string
  uploader: string
  duration: number
  thumbnail: string
  webpage_url: string
  formats: FormatInfo[]
}

export interface ParseResponse {
  video_info: VideoInfo
}

export interface DownloadTask {
  task_id: string
  url: string
  title: string
  thumbnail: string
  status: TaskStatus
  percentage: number
  speed: number
  eta: number
  downloaded_bytes: number
  total_bytes: number | null
  error_message: string
  retry_count: number
}

export interface DownloadResponse {
  task_id: string
  status: TaskStatus
}

export interface DownloadRequest {
  url: string
  format_selector: string
  save_path?: string
}

export interface TaskListResponse {
  tasks: DownloadTask[]
  total: number
}

export interface ProgressData {
  percentage: number
  speed: number
  eta: number
  downloaded_bytes: number
  total_bytes: number | null
}

export interface StatusData {
  status: TaskStatus
  title?: string
  thumbnail?: string
  message?: string
}

export interface ErrorData {
  message: string
  retryable: boolean
}

export interface CompleteData {
  filepath: string
}

export interface WSMessage {
  type: WSMessageType
  task_id: string
  data: ProgressData | StatusData | ErrorData | CompleteData
}

export interface ProxyConfig {
  enabled: boolean
  proxy_type: 'http' | 'socks5'
  host: string
  port: number
  username: string
  password: string
}

export interface Settings {
  proxy: ProxyConfig
  save_path: string
  filename_template: string
  max_concurrent: number
  max_retries: number
  retry_interval: number
}

/** 格式快捷选项 */
export interface QuickFormatOption {
  label: string
  desc: string
  selector: string
  icon: string
}
