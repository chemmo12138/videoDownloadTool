"""自定义异常体系与错误信息转译。

所有业务异常继承自 DownloadToolError，携带 message 与 retryable 标记，
便于上层统一处理与向用户推送友好提示。
"""
import re

# ANSI 转义码正则（yt-dlp 错误信息中常带有颜色码）
_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def strip_ansi(text: str) -> str:
    """移除字符串中的 ANSI 转义码。"""
    return _ANSI_RE.sub("", text)


class DownloadToolError(Exception):
    """所有自定义异常的基类。"""

    def __init__(self, message: str, retryable: bool = False):
        self.message = message
        self.retryable = retryable
        super().__init__(message)


class NetworkError(DownloadToolError):
    """网络错误（连接中断、超时、DNS 解析失败）。"""

    def __init__(self, message: str = "网络连接异常"):
        super().__init__(message, retryable=True)


class InvalidURLError(DownloadToolError):
    """URL 无效或视频不存在。"""

    def __init__(self, message: str = "无效的视频链接或视频不存在"):
        super().__init__(message, retryable=False)


class DownloadError(DownloadToolError):
    """下载过程错误（分片失败、合并失败等）。"""

    def __init__(self, message: str, retryable: bool = True):
        super().__init__(message, retryable=retryable)


class DiskSpaceError(DownloadToolError):
    """磁盘空间不足。"""

    def __init__(self, message: str = "磁盘空间不足"):
        super().__init__(message, retryable=False)


class ProxyError(DownloadToolError):
    """代理连接失败。"""

    def __init__(self, message: str = "代理连接失败"):
        super().__init__(message, retryable=True)


class ParseError(DownloadToolError):
    """视频解析失败。"""

    def __init__(self, message: str = "视频解析失败"):
        super().__init__(message, retryable=False)


class TaskNotFoundError(DownloadToolError):
    """任务不存在。"""

    def __init__(self, task_id: str = ""):
        msg = f"任务不存在: {task_id}" if task_id else "任务不存在"
        super().__init__(msg, retryable=False)


# yt-dlp 技术性错误 → 用户友好提示的正则映射表
_ERROR_TRANSLATIONS: list[tuple[str, str]] = [
    (r"HTTP Error 412", "网站反爬拦截（412），请稍后重试或在设置中配置 Cookie"),
    (r"HTTP Error 404", "视频不存在或已被删除"),
    (r"HTTP Error 403", "访问被拒绝，可能需要登录或受地区限制"),
    (r"HTTP Error 429", "请求过于频繁，请稍后重试"),
    (r"HTTP Error 451", "该视频因法律原因不可用"),
    (r"unable to extract", "无法解析该视频，可能网站已变更"),
    (r"Unable to download JSON metadata", "获取视频信息失败，可能被网站拦截，请稍后重试"),
    (r"Failed to parse JSON", "视频信息解析失败，可能被网站限流，请稍后重试"),
    (r"Connection refused", "连接被拒绝，请检查网络或代理"),
    (r"timed out", "连接超时，请检查网络"),
    (r"Unsupported URL", "不支持的视频网站"),
    (r"Proxy error", "代理连接失败，请检查代理配置"),
    (r"Video unavailable", "视频不可用或已被删除"),
    (r"Private video", "视频为私有，无法访问"),
    (r"geo(?:graphical)? restricted", "该视频受地区限制"),
    (r"copyright", "视频因版权原因不可用"),
    (r"socket\.timeout", "网络连接超时"),
    (r"Temporary failure in name resolution", "DNS 解析失败，请检查网络"),
    (r"Sign in to confirm", "需要登录验证，请在设置中配置 Cookie"),
    (r"report this issue", "解析异常，请稍后重试或更新 yt-dlp"),
]


def translate_error(raw_msg: str) -> str:
    """将 yt-dlp 技术性错误信息转译为用户友好提示。

    Args:
        raw_msg: 原始错误信息字符串。

    Returns:
        转译后的用户友好提示；无匹配时返回带原始信息的通用错误。
    """
    # 先清理 ANSI 颜色码
    clean_msg = strip_ansi(raw_msg)
    for pattern, friendly in _ERROR_TRANSLATIONS:
        if re.search(pattern, clean_msg, re.IGNORECASE):
            return friendly
    return f"下载失败：{clean_msg}"
