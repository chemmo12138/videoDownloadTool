"""WebSocket 连接管理器。

维护客户端连接列表，提供连接/断开/广播能力。
广播时自动清理已失效的连接。
"""
import asyncio
import json
import logging
from typing import Set

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class WSManager:
    """WebSocket 连接管理器，维护客户端列表并广播消息。

    通过 asyncio.Lock 保护连接集合的并发读写，
    广播时捕获失效连接并统一清理。
    """

    def __init__(self) -> None:
        self._connections: Set[WebSocket] = set()
        self._lock = asyncio.Lock()

    async def connect(self, ws: WebSocket) -> None:
        """接受连接并加入连接集合。"""
        await ws.accept()
        async with self._lock:
            self._connections.add(ws)
        logger.info("WebSocket 客户端已连接，当前连接数: %d", len(self._connections))

    async def disconnect(self, ws: WebSocket) -> None:
        """从连接集合移除指定连接。"""
        async with self._lock:
            self._connections.discard(ws)
        logger.info("WebSocket 客户端已断开，当前连接数: %d", len(self._connections))

    @property
    def connection_count(self) -> int:
        """当前活跃连接数。"""
        return len(self._connections)

    async def broadcast(self, message: dict) -> None:
        """向所有连接广播消息（dict 会被序列化为 JSON）。

        发送失败的连接会被收集并在广播结束后统一清理。
        """
        if not self._connections:
            return

        text = json.dumps(message, ensure_ascii=False)
        dead: list[WebSocket] = []

        for ws in list(self._connections):
            try:
                await ws.send_text(text)
            except Exception as e:
                logger.debug("广播时连接失效，将清理: %s", e)
                dead.append(ws)

        if dead:
            async with self._lock:
                for ws in dead:
                    self._connections.discard(ws)
            logger.info("清理失效连接 %d 个，剩余: %d", len(dead), len(self._connections))

    async def send_to(self, ws: WebSocket, message: dict) -> None:
        """向单个连接发送消息。"""
        try:
            await ws.send_text(json.dumps(message, ensure_ascii=False))
        except Exception as e:
            logger.warning("发送消息失败: %s", e)
            await self.disconnect(ws)
