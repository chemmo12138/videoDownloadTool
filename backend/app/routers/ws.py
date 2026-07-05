"""WebSocket 实时推送端点。

GET /ws — 建立 WebSocket 连接，接收所有任务的进度/状态/错误/完成消息。
"""
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.utils.ws_manager import WSManager

logger = logging.getLogger(__name__)

router = APIRouter()


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket 端点。

    连接建立后，客户端将持续接收所有任务的实时消息，
    直到客户端主动断开或服务端关闭。
    """
    ws_manager: WSManager = getattr(websocket.app.state, "ws", None)
    if ws_manager is None:
        # 配置未就绪，直接关闭连接
        await websocket.close(code=1011, reason="服务未就绪")
        return

    await ws_manager.connect(websocket)
    logger.info("WebSocket 已连接，当前连接数: %d", ws_manager.connection_count)

    try:
        # 主要为接收客户端心跳/断开检测，消息内容忽略
        while True:
            try:
                await websocket.receive_text()
            except WebSocketDisconnect:
                break
    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.debug("WebSocket 异常: %s", e)
    finally:
        await ws_manager.disconnect(websocket)
        logger.info("WebSocket 已断开，当前连接数: %d", ws_manager.connection_count)
