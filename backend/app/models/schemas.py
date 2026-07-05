"""Pydantic 数据模型定义。

包含任务状态枚举、视频格式信息、视频元信息、请求/响应模型、
WebSocket 消息协议、代理与应用设置模型。
"""
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class TaskStatus(str, Enum):
    """下载任务状态。"""
    WAITING = "waiting"          # 等待中（排队）
    PARSING = "parsing"          # 解析中
    DOWNLOADING = "downloading"  # 下载中
    PAUSED = "paused"            # 已暂停
    COMPLETED = "completed"      # 已完成
    FAILED = "failed"            # 失败
    CANCELED = "canceled"        # 已取消


class FormatInfo(BaseModel):
    """单个视频格式信息。"""
    format_id: str
    ext: str
    resolution: str = Field(description="如 1920x1080")
    height: Optional[int] = Field(default=None, description="如 1080")
    fps: Optional[float] = None
    vcodec: str = Field(description="视频编码，none 表示纯音频")
    acodec: str = Field(description="音频编码，none 表示纯视频")
    filesize: Optional[int] = Field(default=None, description="字节")
    filesize_approx: Optional[int] = None
    tbr: Optional[float] = Field(default=None, description="总码率 kbps")
    note: str = Field(default="", description="yt-dlp 格式备注")


class VideoInfo(BaseModel):
    """视频元信息。"""
    title: str
    uploader: str
    duration: int = Field(description="秒")
    thumbnail: str = Field(description="缩略图 URL")
    webpage_url: str
    formats: list[FormatInfo]


class ParseRequest(BaseModel):
    """URL 解析请求。"""
    url: str = Field(description="视频 URL")


class ParseResponse(BaseModel):
    """URL 解析响应。"""
    video_info: VideoInfo


class DownloadRequest(BaseModel):
    """下载请求。"""
    url: str
    format_selector: str = Field(
        description="yt-dlp format 表达式，如 bestvideo[height<=1080]+bestaudio/best"
    )
    save_path: Optional[str] = Field(default=None, description="自定义保存路径，为空则用全局设置")
    title: Optional[str] = Field(default=None, description="视频标题（由前端解析时传入）")
    thumbnail: Optional[str] = Field(default=None, description="视频缩略图 URL（由前端传入）")


class DownloadResponse(BaseModel):
    """下载响应。"""
    task_id: str
    status: TaskStatus


class TaskInfo(BaseModel):
    """任务详情。"""
    task_id: str
    url: str
    title: str = ""
    thumbnail: str = ""
    status: TaskStatus
    percentage: float = 0.0
    speed: float = 0.0          # bytes/s
    eta: int = 0                # 秒
    downloaded_bytes: int = 0
    total_bytes: Optional[int] = None
    error_message: str = ""
    retry_count: int = 0


class TaskListResponse(BaseModel):
    """任务列表响应。"""
    tasks: list[TaskInfo]
    total: int


class PatchTaskRequest(BaseModel):
    """暂停/继续任务请求。"""
    action: str = Field(description="pause | resume")


class ProxyConfig(BaseModel):
    """代理配置。"""
    enabled: bool = False
    proxy_type: str = "http"    # http | socks5
    host: str = ""
    port: int = 0
    username: str = ""
    password: str = ""

    @property
    def proxy_url(self) -> Optional[str]:
        """组装代理 URL，未启用或无主机时返回 None。"""
        if not self.enabled or not self.host:
            return None
        auth = f"{self.username}:{self.password}@" if self.username else ""
        return f"{self.proxy_type}://{auth}{self.host}:{self.port}"


class SettingsModel(BaseModel):
    """应用设置。"""
    proxy: ProxyConfig = Field(default_factory=ProxyConfig)
    save_path: str = Field(default="~/Downloads", description="下载保存目录")
    filename_template: str = "%(title)s.%(ext)s"
    max_concurrent: int = Field(default=3, ge=1, le=10)
    max_retries: int = Field(default=3, ge=0, le=10)
    retry_interval: float = Field(default=2.0, description="重试间隔秒")


class WSMessage(BaseModel):
    """WebSocket 统一消息格式。"""
    type: str = Field(description="消息类型: progress | status | error | complete")
    task_id: str
    data: dict
