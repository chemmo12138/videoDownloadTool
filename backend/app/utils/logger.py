"""日志初始化模块。

配置控制台 + 文件双输出，文件日志使用 RotatingFileHandler 轮转。
日志目录: ~/.video_download_tool/logs/
"""
import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

_LOG_DIR: Path = Path.home() / ".video_download_tool" / "logs"
_LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

_configured = False


def setup_logging(level: int = logging.INFO) -> logging.Logger:
    """初始化全局日志配置，重复调用安全。

    Args:
        level: 日志级别，默认 INFO。

    Returns:
        根日志记录器。
    """
    global _configured
    if _configured:
        return logging.getLogger()

    _LOG_DIR.mkdir(parents=True, exist_ok=True)

    formatter = logging.Formatter(_LOG_FORMAT, datefmt=_DATE_FORMAT)

    # 控制台输出
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    console_handler.setLevel(level)

    # 文件输出（单文件 2MB，保留 5 个备份）
    file_handler = RotatingFileHandler(
        _LOG_DIR / "app.log",
        maxBytes=2 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    file_handler.setLevel(level)

    root = logging.getLogger()
    root.setLevel(level)
    # 清除可能存在的默认 handler，避免重复输出
    root.handlers.clear()
    root.addHandler(console_handler)
    root.addHandler(file_handler)

    _configured = True
    root.info("日志系统初始化完成，日志目录: %s", _LOG_DIR)
    return root


def get_log_dir() -> Path:
    """返回日志目录路径。"""
    return _LOG_DIR
