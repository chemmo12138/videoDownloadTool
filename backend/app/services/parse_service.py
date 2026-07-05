"""URL 解析服务。

通过 asyncio.to_thread 将同步的 yt-dlp 解析调用放入线程池执行，
不阻塞 FastAPI 事件循环。
"""
import asyncio
import logging

from app.config.settings import Settings
from app.core.downloader import YtDlpDownloader
from app.core.parser import FormatParser
from app.models.schemas import VideoInfo

logger = logging.getLogger(__name__)


class ParseService:
    """URL 解析服务，通过线程池异步执行 yt-dlp 解析。"""

    def __init__(self, settings: Settings):
        self._settings = settings
        self._parser = FormatParser()

    async def parse(self, url: str) -> VideoInfo:
        """解析视频 URL，返回结构化视频信息。

        在线程池中执行同步的 yt-dlp extract_info 调用，
        不阻塞 asyncio 事件循环。

        Args:
            url: 视频 URL。

        Returns:
            结构化的 VideoInfo 对象。
        """
        logger.info("开始解析 URL: %s", url)
        downloader = YtDlpDownloader(self._settings)
        # 在线程池执行同步解析
        raw_info = await asyncio.to_thread(downloader.extract_formats, url)
        # 结构化解析结果（纯 CPU 操作，无需线程池）
        video_info = self._parser.parse(raw_info)
        return video_info
