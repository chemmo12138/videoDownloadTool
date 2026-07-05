"""下载任务调度服务。

职责：
- 创建下载任务并分配 task_id
- asyncio.Semaphore 控制最大并发下载数
- 任务状态流转（waiting → downloading → completed/failed/canceled/paused）
- 自动重试（可重试异常，指数退避）
- 进度转发协程：从 asyncio.Queue 读取进度并广播 WebSocket
- 取消/暂停/继续/删除任务
"""
import asyncio
import logging
import uuid
from typing import Optional

from app.config.settings import Settings
from app.core.downloader import YtDlpDownloader
from app.core.exceptions import DownloadToolError, TaskNotFoundError
from app.models.schemas import TaskInfo, TaskStatus
from app.utils.ws_manager import WSManager

logger = logging.getLogger(__name__)


class DownloadTask:
    """单个下载任务的运行时上下文。"""

    def __init__(self, task_id: str, url: str, format_selector: str):
        self.task_id = task_id
        self.url = url
        self.format_selector = format_selector
        self.info = TaskInfo(
            task_id=task_id,
            url=url,
            title="解析中...",
            thumbnail="",
            status=TaskStatus.WAITING,
        )
        self.downloader: Optional[YtDlpDownloader] = None
        self.progress_queue: asyncio.Queue = asyncio.Queue()
        self._async_task: Optional[asyncio.Task] = None
        self._forwarder_task: Optional[asyncio.Task] = None
        self.save_path: str = ""


class DownloadService:
    """下载任务调度服务。"""

    def __init__(self, settings: Settings, ws_manager: WSManager):
        self._settings = settings
        self._ws = ws_manager
        self._semaphore = asyncio.Semaphore(settings.max_concurrent)
        self._tasks: dict[str, DownloadTask] = {}

    async def create_task(
        self, url: str, format_selector: str, save_path: str = "",
        title: str = "", thumbnail: str = "",
    ) -> str:
        """创建下载任务并开始执行。

        Args:
            url: 视频 URL。
            format_selector: yt-dlp format 表达式。
            save_path: 可选自定义保存路径，为空则用全局设置。
            title: 视频标题（由前端解析时传入）。
            thumbnail: 视频缩略图 URL。

        Returns:
            新任务的 task_id。
        """
        task_id = str(uuid.uuid4())
        task = DownloadTask(task_id, url, format_selector)
        task.save_path = save_path or ""
        if title:
            task.info.title = title
        if thumbnail:
            task.info.thumbnail = thumbnail
        self._tasks[task_id] = task

        logger.info("创建下载任务 [task=%s] url=%s", task_id, url)

        # 异步启动任务执行
        task._async_task = asyncio.create_task(self._run_task(task))
        return task_id

    async def _run_task(self, task: DownloadTask) -> None:
        """任务执行主流程：获取信号量 → 广播下载中状态 → 带重试执行。"""
        try:
            # 等待并发许可
            await self._broadcast_status(task, TaskStatus.WAITING)
            async with self._semaphore:
                await self._broadcast_status(task, TaskStatus.DOWNLOADING)
                await self._run_with_retry(task)
        except asyncio.CancelledError:
            # 任务被取消（外部 cancel_task 或应用关闭）
            task.info.status = TaskStatus.CANCELED
            await self._broadcast_status(task, TaskStatus.CANCELED)
            logger.info("任务已取消 [task=%s]", task.task_id)
        except Exception as e:
            logger.exception("任务执行未预期异常 [task=%s]", task.task_id)
            task.info.status = TaskStatus.FAILED
            task.info.error_message = f"未知错误: {e}"
            await self._ws.broadcast({
                "type": "error",
                "task_id": task.task_id,
                "data": {"message": task.info.error_message, "retryable": False},
            })

    async def _run_with_retry(self, task: DownloadTask) -> None:
        """带重试的下载执行。

        可重试异常按指数退避间隔重试，重试耗尽标记失败。
        """
        max_retries = self._settings.max_retries

        for attempt in range(max_retries + 1):
            # 检查取消
            if task.info.status == TaskStatus.CANCELED:
                return

            try:
                task.downloader = YtDlpDownloader(self._settings)
                task.downloader.set_progress_queue(task.progress_queue)
                # 注入任务级自定义保存路径
                if task.save_path:
                    task.downloader.set_save_path(task.save_path)

                # 启动进度转发协程
                task._forwarder_task = asyncio.create_task(
                    self._forward_progress(task)
                )

                # 在线程池执行同步下载
                filepath = await asyncio.to_thread(
                    task.downloader.download,
                    task.url,
                    task.format_selector,
                    task.task_id,
                )

                # 停止进度转发
                if task._forwarder_task:
                    task._forwarder_task.cancel()

                # 标记完成
                task.info.status = TaskStatus.COMPLETED
                task.info.percentage = 100.0
                await self._ws.broadcast({
                    "type": "complete",
                    "task_id": task.task_id,
                    "data": {"filepath": filepath or ""},
                })
                logger.info("任务完成 [task=%s]", task.task_id)
                return

            except DownloadToolError as e:
                task.info.error_message = e.message
                task.info.retry_count = attempt

                if e.retryable and attempt < max_retries:
                    delay = self._settings.retry_interval * (attempt + 1)
                    logger.warning(
                        "任务重试 [task=%s] 第 %d/%d 次，%.1fs 后重试: %s",
                        task.task_id, attempt + 1, max_retries, delay, e.message,
                    )
                    await self._ws.broadcast({
                        "type": "status",
                        "task_id": task.task_id,
                        "data": {
                            "status": "retrying",
                            "message": f"第 {attempt + 1} 次重试...",
                        },
                    })
                    await asyncio.sleep(delay)
                    continue

                # 不可重试或重试耗尽
                task.info.status = TaskStatus.FAILED
                await self._ws.broadcast({
                    "type": "error",
                    "task_id": task.task_id,
                    "data": {"message": e.message, "retryable": e.retryable},
                })
                logger.error("任务失败 [task=%s]: %s", task.task_id, e.message)
                return

            except Exception as e:
                logger.exception("下载未预期异常 [task=%s]", task.task_id)
                task.info.status = TaskStatus.FAILED
                task.info.error_message = f"未知错误: {e}"
                await self._ws.broadcast({
                    "type": "error",
                    "task_id": task.task_id,
                    "data": {"message": task.info.error_message, "retryable": False},
                })
                return

    async def _forward_progress(self, task: DownloadTask) -> None:
        """从 asyncio.Queue 读取进度消息并广播到 WebSocket。

        该协程在事件循环中运行，与线程池中的 progress_hooks 通过 Queue 通信。
        """
        try:
            while True:
                msg = await task.progress_queue.get()
                # 更新任务信息缓存
                data = msg.get("data", {})
                if "percentage" in data:
                    task.info.percentage = data["percentage"]
                if "speed" in data:
                    task.info.speed = data["speed"]
                if "eta" in data:
                    task.info.eta = data["eta"]
                if "downloaded_bytes" in data:
                    task.info.downloaded_bytes = data["downloaded_bytes"]
                if "total_bytes" in data:
                    task.info.total_bytes = data["total_bytes"]
                await self._ws.broadcast(msg)
        except asyncio.CancelledError:
            pass

    async def _broadcast_status(
        self, task: DownloadTask, status: TaskStatus
    ) -> None:
        """广播任务状态变更。"""
        task.info.status = status
        await self._ws.broadcast({
            "type": "status",
            "task_id": task.task_id,
            "data": {
                "status": status.value,
                "title": task.info.title,
                "thumbnail": task.info.thumbnail,
            },
        })

    async def cancel_task(self, task_id: str) -> bool:
        """取消指定任务。

        Args:
            task_id: 任务 ID。

        Returns:
            取消成功返回 True，任务不存在或已完成返回 False。
        """
        task = self._tasks.get(task_id)
        if not task:
            raise TaskNotFoundError(task_id)

        # 已终态任务不可取消
        if task.info.status in (TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELED):
            return False

        # 通知 downloader 取消
        if task.downloader:
            task.downloader.cancel()

        # 取消异步任务
        if task._async_task and not task._async_task.done():
            task._async_task.cancel()

        task.info.status = TaskStatus.CANCELED
        await self._broadcast_status(task, TaskStatus.CANCELED)
        logger.info("任务已取消 [task=%s]", task_id)
        return True

    async def pause_task(self, task_id: str) -> bool:
        """暂停指定任务。

        Returns:
            暂停成功返回 True，任务不存在或非下载中返回 False。
        """
        task = self._tasks.get(task_id)
        if not task:
            raise TaskNotFoundError(task_id)

        if task.info.status != TaskStatus.DOWNLOADING:
            return False

        if task.downloader:
            task.downloader.pause()

        await self._broadcast_status(task, TaskStatus.PAUSED)
        logger.info("任务已暂停 [task=%s]", task_id)
        return True

    async def resume_task(self, task_id: str) -> bool:
        """恢复已暂停的任务。

        Returns:
            恢复成功返回 True，任务不存在或非暂停状态返回 False。
        """
        task = self._tasks.get(task_id)
        if not task:
            raise TaskNotFoundError(task_id)

        if task.info.status != TaskStatus.PAUSED:
            return False

        if task.downloader:
            task.downloader.resume()

        await self._broadcast_status(task, TaskStatus.DOWNLOADING)
        logger.info("任务已恢复 [task=%s]", task_id)
        return True

    async def delete_task(self, task_id: str) -> bool:
        """删除任务记录。

        若任务仍在进行中会先取消。

        Returns:
            删除成功返回 True。
        """
        task = self._tasks.get(task_id)
        if not task:
            raise TaskNotFoundError(task_id)

        # 进行中的任务先取消
        if task.info.status in (TaskStatus.DOWNLOADING, TaskStatus.WAITING, TaskStatus.PAUSED):
            await self.cancel_task(task_id)

        del self._tasks[task_id]
        logger.info("任务已删除 [task=%s]", task_id)
        return True

    async def retry_task(self, task_id: str) -> bool:
        """重试已失败的任务。

        Returns:
            重试启动成功返回 True。
        """
        task = self._tasks.get(task_id)
        if not task:
            raise TaskNotFoundError(task_id)

        if task.info.status != TaskStatus.FAILED:
            return False

        task.info.error_message = ""
        task.info.retry_count = 0
        task.info.percentage = 0.0
        task.info.speed = 0.0
        task.info.eta = 0
        task.info.downloaded_bytes = 0
        task.info.total_bytes = None

        # 重新启动任务
        task._async_task = asyncio.create_task(self._run_task(task))
        logger.info("任务重试 [task=%s]", task_id)
        return True

    def get_task(self, task_id: str) -> Optional[TaskInfo]:
        """获取单个任务信息。"""
        task = self._tasks.get(task_id)
        return task.info if task else None

    def update_concurrency(self, max_concurrent: int) -> None:
        """动态调整最大并发下载数。

        重新创建信号量。注意：已在等待的旧信号量许可仍按旧值释放，
        新创建的任务将受新信号量约束。建议在无任务运行时调整。

        Args:
            max_concurrent: 新的最大并发数。
        """
        max_concurrent = max(1, min(10, int(max_concurrent)))
        self._semaphore = asyncio.Semaphore(max_concurrent)
        logger.info("最大并发数已调整为 %d", max_concurrent)

    def get_all_tasks(self) -> list[TaskInfo]:
        """获取所有任务信息列表。"""
        return [t.info for t in self._tasks.values()]

    def update_task_meta(
        self, task_id: str, title: str = "", thumbnail: str = ""
    ) -> None:
        """更新任务元信息（标题、缩略图），供解析阶段回填。"""
        task = self._tasks.get(task_id)
        if task:
            if title:
                task.info.title = title
            if thumbnail:
                task.info.thumbnail = thumbnail
