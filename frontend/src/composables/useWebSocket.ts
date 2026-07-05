import { ref, onUnmounted } from 'vue'
import { MessagePlugin } from 'tdesign-vue-next'
import type { WSMessage } from '@/types'

/**
 * WebSocket 连接管理组合式函数。
 *
 * 特性：
 * - 自动连接 / 断线指数退避重连（最多 5 次）
 * - 连接状态响应式
 * - 消息回调分发
 */
export function useWebSocket(onMessage: (msg: WSMessage) => void) {
  const connected = ref(false)
  const reconnecting = ref(false)
  let ws: WebSocket | null = null
  let reconnectAttempts = 0
  const maxReconnect = 5
  let reconnectTimer: ReturnType<typeof setTimeout> | null = null
  let manualClose = false

  function getWsUrl(): string {
    const protocol = location.protocol === 'https:' ? 'wss:' : 'ws:'
    return `${protocol}//${location.host}/ws`
  }

  function connect() {
    if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) {
      return
    }
    manualClose = false
    ws = new WebSocket(getWsUrl())

    ws.onopen = () => {
      connected.value = true
      reconnecting.value = false
      reconnectAttempts = 0
    }

    ws.onmessage = (event) => {
      try {
        const msg: WSMessage = JSON.parse(event.data)
        onMessage(msg)
      } catch (e) {
        console.error('[WS] 消息解析失败', e)
      }
    }

    ws.onclose = () => {
      connected.value = false
      if (!manualClose && reconnectAttempts < maxReconnect) {
        reconnecting.value = true
        const delay = Math.min(1000 * 2 ** reconnectAttempts, 30000)
        reconnectAttempts++
        reconnectTimer = setTimeout(connect, delay)
      } else if (reconnectAttempts >= maxReconnect) {
        reconnecting.value = false
        MessagePlugin.warning('WebSocket 重连失败，请刷新页面')
      }
    }

    ws.onerror = () => {
      ws?.close()
    }
  }

  function disconnect() {
    manualClose = true
    if (reconnectTimer) {
      clearTimeout(reconnectTimer)
      reconnectTimer = null
    }
    if (ws) {
      ws.close()
      ws = null
    }
    connected.value = false
    reconnecting.value = false
  }

  onUnmounted(disconnect)

  return { connected, reconnecting, connect, disconnect }
}
