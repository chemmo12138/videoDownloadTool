import type { DownloadTask, FormatInfo } from '@/types'

/** 格式化文件大小 */
export function formatBytes(bytes: number | null | undefined): string {
  if (!bytes || bytes <= 0) return '未知'
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  let i = 0
  let size = bytes
  while (size >= 1024 && i < units.length - 1) {
    size /= 1024
    i++
  }
  return `${size.toFixed(i === 0 ? 0 : 1)} ${units[i]}`
}

/** 格式化下载速度 */
export function formatSpeed(bytesPerSec: number): string {
  if (!bytesPerSec || bytesPerSec <= 0) return '0 B/s'
  return `${formatBytes(bytesPerSec)}/s`
}

/** 格式化时长（秒 → mm:ss 或 hh:mm:ss） */
export function formatDuration(seconds: number): string {
  if (!seconds || seconds < 0) return '00:00'
  const h = Math.floor(seconds / 3600)
  const m = Math.floor((seconds % 3600) / 60)
  const s = Math.floor(seconds % 60)
  const pad = (n: number) => n.toString().padStart(2, '0')
  return h > 0 ? `${pad(h)}:${pad(m)}:${pad(s)}` : `${pad(m)}:${pad(s)}`
}

/** 格式化 ETA */
export function formatEta(seconds: number): string {
  if (!seconds || seconds <= 0) return '--'
  if (seconds < 60) return `${seconds}s`
  const m = Math.floor(seconds / 60)
  const s = seconds % 60
  return `${m}m${s}s`
}

/** 任务状态对应的中文标签 */
export function statusLabel(status: DownloadTask['status']): string {
  const map: Record<string, string> = {
    waiting: '等待中',
    parsing: '解析中',
    downloading: '下载中',
    paused: '已暂停',
    completed: '已完成',
    failed: '失败',
    canceled: '已取消',
    retrying: '重试中',
  }
  return map[status] || status
}

/** 任务状态对应的颜色 */
export function statusColor(status: DownloadTask['status']): string {
  const map: Record<string, string> = {
    waiting: '#94A3B8',
    parsing: '#0EA5E9',
    downloading: '#06B6D4',
    paused: '#F59E0B',
    completed: '#22C55E',
    failed: '#EF4444',
    canceled: '#64748B',
    retrying: '#F59E0B',
  }
  return map[status] || '#94A3B8'
}

/** 判断任务是否处于终态 */
export function isTerminal(status: DownloadTask['status']): boolean {
  return ['completed', 'failed', 'canceled'].includes(status)
}

/** 计算格式大小（优先 filesize，其次 filesize_approx） */
export function formatSize(fmt: FormatInfo): string {
  return formatBytes(fmt.filesize || fmt.filesize_approx)
}

/** 判断是否为纯音频格式 */
export function isAudioOnly(fmt: FormatInfo): boolean {
  return fmt.vcodec === 'none' && fmt.acodec !== 'none'
}

/** 判断是否为纯视频格式 */
export function isVideoOnly(fmt: FormatInfo): boolean {
  return fmt.acodec === 'none' && fmt.vcodec !== 'none'
}

/** 格式快捷选项 */
export const QUICK_FORMATS = [
  { label: '最佳质量', desc: '最高分辨率视频 + 音频', selector: 'bestvideo+bestaudio/best', icon: 'crown' },
  { label: '1080p', desc: '1080p 视频 + 音频', selector: 'bestvideo[height<=1080]+bestaudio/best[height<=1080]', icon: 'monitor' },
  { label: '720p', desc: '720p 视频 + 音频', selector: 'bestvideo[height<=720]+bestaudio/best[height<=720]', icon: 'tablet' },
  { label: '仅音频', desc: '最佳音频轨道（MP3）', selector: 'bestaudio/best', icon: 'music' },
]
