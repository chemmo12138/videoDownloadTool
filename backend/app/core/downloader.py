"""yt-dlp 封装：提供视频解析与下载接口。

关键约束：
- YoutubeDL 实例不可跨线程使用，每个任务在线程内创建独立实例。
- progress_hooks 回调在线程池线程执行，仅做数据封装 + queue.put_nowait()，
  不执行任何异步操作。
- 进度推送 500ms 节流，避免高频消息压垮前端。
- 通过 threading.Event 支持暂停/继续。
- 取消下载通过在 progress_hooks 回调内抛出异常实现。
"""
import asyncio
import logging
import threading
import time
from typing import Any, Optional

import yt_dlp

from app.config.settings import Settings
from app.core.exceptions import (
    DownloadError,
    InvalidURLError,
    NetworkError,
    ProxyError,
    strip_ansi,
    translate_error,
)

logger = logging.getLogger(__name__)

# 进度推送节流间隔（秒）
_PROGRESS_THROTTLE = 0.5

# 模拟真实浏览器的请求头，绕过 Bilibili/YouTube 等站点的反爬检测（HTTP 412 / 403）
_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)

# 通用 HTTP 请求头，使 yt-dlp 请求看起来像浏览器访问
# 注意：不含 Accept-Encoding（避免 br 压缩解码问题）和 Sec-Fetch-*（避免 API 行为异常）
_HTTP_HEADERS = {
    "User-Agent": _USER_AGENT,
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}

# 按站点补充 Referer，Bilibili 尤其依赖此头避免 412
def _referer_for(url: str) -> str:
    url_lower = url.lower()
    if "bilibili.com" in url_lower:
        return "https://www.bilibili.com"
    if "youtube.com" in url_lower or "youtu.be" in url_lower:
        return "https://www.youtube.com"
    if "douyin.com" in url_lower:
        return "https://www.douyin.com"
    if "iqiyi.com" in url_lower:
        return "https://www.iqiyi.com"
    return ""


# 浏览器 Cookie 提取：Bilibili/YouTube 等站点需要会话 Cookie 才能稳定访问 API
# 按优先级尝试：Edge（Windows 默认）→ Chrome → Firefox
_BROWSER_COOKIE_CACHE: Optional[tuple] = None


def _detect_browser_for_cookies() -> Optional[tuple]:
    """检测可用的浏览器以提取 Cookie，结果缓存。

    Returns:
        yt-dlp cookiesfrombrowser 参数元组，如 ('edge',)；
        无可用浏览器时返回 None。
    """
    global _BROWSER_COOKIE_CACHE
    if _BROWSER_COOKIE_CACHE is not None:
        return _BROWSER_COOKIE_CACHE if _BROWSER_COOKIE_CACHE != ("none",) else None

    import os
    import platform

    system = platform.system()
    candidates: list[tuple[str, ...]] = []

    if system == "Windows":
        local_app = os.environ.get("LOCALAPPDATA", "")
        candidates = [
            ("edge", os.path.join(local_app, "Microsoft", "Edge", "User Data")),
            ("chrome", os.path.join(local_app, "Google", "Chrome", "User Data")),
        ]
    elif system == "Darwin":
        home = os.path.expanduser("~")
        candidates = [
            ("chrome", os.path.join(home, "Library", "Application Support", "Google", "Chrome")),
            ("edge", os.path.join(home, "Library", "Application Support", "Microsoft Edge")),
        ]
    else:  # Linux
        home = os.path.expanduser("~")
        candidates = [
            ("chrome", os.path.join(home, ".config", "google-chrome")),
            ("edge", os.path.join(home, ".config", "microsoft-edge")),
        ]

    for browser, path in candidates:
        if os.path.exists(path):
            logger.info("检测到可用浏览器用于 Cookie 提取: %s", browser)
            _BROWSER_COOKIE_CACHE = (browser,)
            return _BROWSER_COOKIE_CACHE

    logger.info("未检测到可用浏览器，跳过 Cookie 提取")
    _BROWSER_COOKIE_CACHE = ("none",)
    return None


# Bilibili 会话 Cookie 缓存（buvid3/buvid4），避免每次解析都重新获取
_BILI_COOKIE_CACHE: Optional[str] = None
_BILI_COOKIE_FETCH_TIME: float = 0.0


def _fetch_bilibili_cookies() -> str:
    """通过 Bilibili 公开 API 获取会话 Cookie（buvid3/buvid4）。

    Bilibili 的 playurl API 需要这些 Cookie 才能稳定返回 JSON 数据，
    否则可能返回空内容导致 JSONDecodeError。

    Returns:
        Cookie 字符串（如 "buvid3=xxx; buvid4=xxx"），失败返回空字符串。
    """
    global _BILI_COOKIE_CACHE, _BILI_COOKIE_FETCH_TIME

    # 缓存 10 分钟内有效
    if _BILI_COOKIE_CACHE and (time.time() - _BILI_COOKIE_FETCH_TIME < 600):
        return _BILI_COOKIE_CACHE

    import json as _json
    import urllib.request

    try:
        req = urllib.request.Request(
            "https://api.bilibili.com/x/frontend/finger/spi",
            headers={
                "User-Agent": _USER_AGENT,
                "Referer": "https://www.bilibili.com",
            },
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = _json.loads(resp.read().decode("utf-8"))
            b3 = data.get("data", {}).get("b_3", "")
            b4 = data.get("data", {}).get("b_4", "")
            if b3:
                cookie = f"buvid3={b3}; buvid4={b4}"
                _BILI_COOKIE_CACHE = cookie
                _BILI_COOKIE_FETCH_TIME = time.time()
                logger.info("成功获取 Bilibili 会话 Cookie")
                return cookie
    except Exception as e:
        logger.warning("获取 Bilibili Cookie 失败: %s", e)

    return ""


# 抖音会话 Cookie 缓存
_DOUYIN_COOKIE_CACHE: Optional[str] = None
_DOUYIN_COOKIE_FETCH_TIME: float = 0.0


def _fetch_douyin_cookies() -> str:
    """通过访问抖音首页获取会话 Cookie（ttwid 等）。

    抖音的 API 需要新鲜 Cookie（ttwid）才能访问，
    否则会报 "Fresh cookies are needed" 错误。

    Returns:
        Cookie 字符串，失败返回空字符串。
    """
    global _DOUYIN_COOKIE_CACHE, _DOUYIN_COOKIE_FETCH_TIME

    # 缓存 5 分钟内有效
    if _DOUYIN_COOKIE_CACHE and (time.time() - _DOUYIN_COOKIE_FETCH_TIME < 300):
        return _DOUYIN_COOKIE_CACHE

    import os
    import subprocess
    import tempfile
    import winreg
    import json as _json
    import urllib.request as _urlreq

    # 查找 Edge 可执行文件路径
    try:
        key = winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe",
        )
        edge_exe = winreg.QueryValue(key, None)
        winreg.CloseKey(key)
    except Exception:
        edge_exe = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
        if not os.path.exists(edge_exe):
            logger.warning("未找到 Edge 浏览器")
            return ""

    try:
        # 启动 Edge 带 remote debugging 端口（不用 headless，确保 JS 完整执行）
        tmp_profile = os.path.join(tempfile.gettempdir(), "edge_douyin_debug")
        port = 19222
        proc = subprocess.Popen(
            [
                edge_exe,
                f"--user-data-dir={tmp_profile}",
                f"--remote-debugging-port={port}",
                "--remote-allow-origins=*",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-gpu",
                "--window-size=800,600",
                "--window-position=-32000,-32000",  # 移到屏幕外
                "about:blank",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        # 等待 debugging 端口就绪
        ws_url = None
        for _ in range(15):
            time.sleep(1)
            try:
                r = _urlreq.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=2)
                data = _json.loads(r.read().decode())
                ws_url = data.get("webSocketDebuggerUrl")
                if ws_url:
                    break
            except Exception:
                continue

        if not ws_url:
            logger.warning("无法连接 Edge debugging 端口")
            proc.kill()
            return ""

        # 获取页面列表，连接到页面级 WebSocket
        import websocket

        # 获取页面 target
        r2 = _urlreq.urlopen(f"http://127.0.0.1:{port}/json", timeout=5)
        targets = _json.loads(r2.read().decode())
        page_target = None
        for t in targets:
            if t.get("type") == "page":
                page_target = t
                break

        if not page_target or not page_target.get("webSocketDebuggerUrl"):
            logger.warning("未找到页面 target")
            proc.kill()
            return ""

        # 连接页面级 WebSocket
        page_ws_url = page_target["webSocketDebuggerUrl"]
        ws = websocket.create_connection(page_ws_url, timeout=15)

        def send_cmd(msg_id, method, params=None):
            """发送 CDP 命令并等待对应 ID 的响应（跳过事件消息）。"""
            payload = {"id": msg_id, "method": method}
            if params:
                payload["params"] = params
            ws.send(_json.dumps(payload))
            # 读取消息直到匹配到我们的 ID
            while True:
                data = _json.loads(ws.recv())
                if data.get("id") == msg_id:
                    return data

        # 启用 Network 域
        send_cmd(1, "Network.enable")

        # 导航到抖音首页
        send_cmd(2, "Page.navigate", {"url": "https://www.douyin.com/"})

        # 等待页面加载和 JS 执行
        time.sleep(12)

        # 用 Network.getCookies 获取所有 Cookie（包括 HttpOnly）
        resp = send_cmd(3, "Network.getCookies", {"urls": ["https://www.douyin.com/"]})
        ws.close()
        proc.kill()

        # 提取 Cookie
        all_cookies = resp.get("result", {}).get("cookies", [])
        if not all_cookies:
            logger.warning("Edge CDP 未获取到抖音 Cookie")
            return ""

        # 提取 document.cookie 返回值
        cookie_str = resp.get("result", {}).get("result", {}).get("value", "")
        # 组装 Cookie 字符串
        cookies = [f"{c['name']}={c['value']}" for c in all_cookies if c.get("name")]
        if not cookies:
            logger.warning("抖音 Cookie 为空")
            return ""

        cookie_str = "; ".join(cookies)
        _DOUYIN_COOKIE_CACHE = cookie_str
        _DOUYIN_COOKIE_FETCH_TIME = time.time()
        logger.info("成功通过 Edge CDP 获取抖音 Cookie (%d 项)", len(cookies))
        return cookie_str
    except ImportError:
        logger.warning("websocket-client 未安装，无法通过 CDP 获取 Cookie")
        return ""
    except Exception as e:
        logger.warning("Edge debugging 获取抖音 Cookie 失败: %s", e)
        try:
            proc.kill()
        except Exception:
            pass
        return ""
        return ""

    return ""


def _write_cookie_file(cookie_str: str, domain: str) -> str:
    """将 Cookie 字符串写入 Netscape 格式的 Cookie 文件。"""
    import os
    import tempfile

    try:
        tmp_path = os.path.join(tempfile.gettempdir(), "yt_cookies.txt")
        lines = ["# Netscape HTTP Cookie File", "# This file is generated by video_download_tool"]
        for pair in cookie_str.split("; "):
            if "=" not in pair:
                continue
            name, value = pair.split("=", 1)
            lines.append(f"{domain}\tTRUE\t/\tTRUE\t0\t{name}\t{value}")
        with open(tmp_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        return tmp_path
    except Exception as e:
        logger.warning("写入 Cookie 文件失败: %s", e)
        return ""


def _fetch_douyin_info_via_cdp(url: str) -> Optional[dict[str, Any]]:
    """通过 Edge CDP 在页面中直接执行抖音 API 调用，绕过签名问题。

    抖音的 web API 需要 a-bogus/X-Bogus 签名参数，这些由 JS 生成。
    通过在 Edge 页面中执行 fetch 调用，让浏览器自动处理签名。

    Args:
        url: 抖音视频 URL。

    Returns:
        yt-dlp 格式的视频信息 dict，失败返回 None。
    """
    import os
    import re
    import subprocess
    import tempfile
    import winreg
    import json as _json
    import urllib.request as _urlreq

    # 提取视频 ID
    # 抖音短链接需要先重定向获取真实 URL，从中提取 aweme_id
    aweme_id = ""
    # 先尝试从 URL 直接提取
    m = re.search(r"/video/(\d+)", url)
    if m:
        aweme_id = m.group(1)
    if not aweme_id:
        m = re.search(r"/share/video/(\d+)", url)
        if m:
            aweme_id = m.group(1)

    # 查找 Edge
    try:
        key = winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe",
        )
        edge_exe = winreg.QueryValue(key, None)
        winreg.CloseKey(key)
    except Exception:
        return None

    try:
        tmp_profile = os.path.join(tempfile.gettempdir(), "edge_douyin_api")
        port = 19333
        # 导航到抖音首页（让 JS 环境 ready）
        proc = subprocess.Popen(
            [
                edge_exe,
                f"--user-data-dir={tmp_profile}",
                f"--remote-debugging-port={port}",
                "--remote-allow-origins=*",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-gpu",
                "--window-size=800,600",
                "--window-position=-32000,-32000",
                "https://www.douyin.com/",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        # 等待端口就绪
        ws_url = None
        for _ in range(15):
            time.sleep(1)
            try:
                r = _urlreq.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=2)
                ws_url = _json.loads(r.read().decode()).get("webSocketDebuggerUrl")
                if ws_url:
                    break
            except Exception:
                continue

        if not ws_url:
            proc.kill()
            return None

        # 等待页面加载
        time.sleep(8)

        # 获取页面 target
        r2 = _urlreq.urlopen(f"http://127.0.0.1:{port}/json", timeout=5)
        targets = _json.loads(r2.read().decode())
        page_target = None
        for t in targets:
            if t.get("type") == "page" and "douyin" in t.get("url", ""):
                page_target = t
                break
        if not page_target:
            for t in targets:
                if t.get("type") == "page":
                    page_target = t
                    break

        if not page_target or not page_target.get("webSocketDebuggerUrl"):
            proc.kill()
            return None

        import websocket

        ws = websocket.create_connection(page_target["webSocketDebuggerUrl"], timeout=15)

        def send_cmd(msg_id, method, params=None):
            payload = {"id": msg_id, "method": method}
            if params:
                payload["params"] = params
            ws.send(_json.dumps(payload))
            while True:
                data = _json.loads(ws.recv())
                if data.get("id") == msg_id:
                    return data

        # 如果还没获取到 aweme_id，导航到短链接让浏览器重定向
        if not aweme_id:
            send_cmd(10, "Page.navigate", {"url": url})
            time.sleep(5)
            # 获取当前 URL（重定向后的）
            resp = send_cmd(11, "Runtime.evaluate", {
                "expression": "window.location.href",
                "returnByValue": True,
            })
            final_url = resp.get("result", {}).get("result", {}).get("value", "")
            m = re.search(r"/video/(\d+)", final_url)
            if m:
                aweme_id = m.group(1)
            else:
                # 也尝试从页面 HTML 中提取
                resp2 = send_cmd(12, "Runtime.evaluate", {
                    "expression": "document.querySelector('script') ? document.querySelector('script').textContent : ''",
                    "returnByValue": True,
                })
                page_text = resp2.get("result", {}).get("result", {}).get("value", "")
                m = re.search(r'"aweme_id"\s*:\s*"(\d+)"', page_text)
                if m:
                    aweme_id = m.group(1)

        if not aweme_id:
            ws.close()
            proc.kill()
            logger.warning("无法提取抖音视频 ID")
            return None

        # 导航回抖音首页（确保正确的页面上下文和 Cookie）
        send_cmd(15, "Page.navigate", {"url": "https://www.douyin.com/"})
        time.sleep(5)

        # 在页面中执行 fetch 调用抖音 API
        js = f"""
        (async () => {{
            try {{
                const resp = await fetch('https://www.douyin.com/aweme/v1/web/aweme/detail/?aweme_id={aweme_id}&aid=6383&cookie_enabled=true&platform=PC&downlink=10', {{
                    headers: {{'Accept': 'application/json', 'Referer': 'https://www.douyin.com/video/{aweme_id}'}},
                    credentials: 'include'
                }});
                const text = await resp.text();
                if (!text) return 'error: empty response';
                return text;
            }} catch(e) {{
                return 'error: ' + e.message;
            }}
        }})()
        """
        resp = send_cmd(20, "Runtime.evaluate", {
            "expression": js,
            "awaitPromise": True,
            "returnByValue": True,
        })
        ws.close()
        proc.kill()

        result_str = resp.get("result", {}).get("result", {}).get("value", "")
        if not result_str or result_str.startswith("error"):
            logger.warning("CDP 调用抖音 API 失败: %s", result_str[:200])
            return None

        try:
            api_data = _json.loads(result_str)
        except _json.JSONDecodeError:
            logger.warning("抖音 API 返回非 JSON: %s", result_str[:200])
            return None
        detail = api_data.get("aweme_detail")
        if not detail:
            logger.warning("抖音 API 返回无 aweme_detail")
            return None

        # 构造 yt-dlp 格式的信息 dict
        video = detail.get("video", {})
        play_addr = video.get("play_addr", {})
        bit_rate = video.get("bit_rate", [])

        formats = []
        # 主播放地址
        url_list = play_addr.get("url_list", [])
        if url_list:
            formats.append({
                "format_id": "play-addr",
                "ext": "mp4",
                "url": url_list[0],
                "width": play_addr.get("width", 0),
                "height": play_addr.get("height", 0),
                "filesize": play_addr.get("data_size", 0) or 0,
                "vcodec": "h264",
                "acodec": "aac",
            })

        # 多码率版本
        for br in bit_rate:
            gear_addr = br.get("play_addr", {})
            gear_urls = gear_addr.get("url_list", [])
            if gear_urls:
                formats.append({
                    "format_id": f"gear-{br.get('gear_name', 'unknown')}",
                    "ext": "mp4",
                    "url": gear_urls[0],
                    "width": gear_addr.get("width", 0),
                    "height": gear_addr.get("height", 0),
                    "filesize": gear_addr.get("data_size", 0) or 0,
                    "tbr": br.get("bit_rate", 0) / 1000 if br.get("bit_rate") else None,
                    "vcodec": "h264",
                    "acodec": "aac",
                    "format_note": br.get("quality_type_str", ""),
                })

        # 构造信息 dict
        author = detail.get("author", {})
        stats = detail.get("statistics", {})
        info = {
            "title": detail.get("desc", "") or "抖音视频",
            "uploader": author.get("nickname", "") or author.get("unique_id", ""),
            "uploader_id": author.get("unique_id", ""),
            "duration": video.get("duration", 0) // 1000 if video.get("duration") else 0,
            "thumbnail": video.get("cover", {}).get("url_list", [""])[0] if video.get("cover") else "",
            "webpage_url": f"https://www.douyin.com/video/{aweme_id}",
            "formats": formats,
            "extractor": "Douyin",
            "id": aweme_id,
        }

        logger.info("CDP 解析抖音视频成功: %s, %d 个格式", info["title"][:30], len(formats))
        return info

    except Exception as e:
        logger.warning("CDP 解析抖音失败: %s", e)
        try:
            proc.kill()
        except Exception:
            pass
        return None
    import os
    import tempfile

    try:
        tmp_path = os.path.join(tempfile.gettempdir(), "yt_cookies.txt")
        lines = ["# Netscape HTTP Cookie File", "# This is generated by video_download_tool"]
        for pair in cookie_str.split("; "):
            if "=" not in pair:
                continue
            name, value = pair.split("=", 1)
            # domain, include_subdomains, path, secure, expires, name, value
            lines.append(f"{domain}\tTRUE\t/\tTRUE\t0\t{name}\t{value}")
        with open(tmp_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        return tmp_path
    except Exception as e:
        logger.warning("写入 Cookie 文件失败: %s", e)
        return ""
    """用 Win32 API 以共享读写模式复制被锁定的文件。

    Edge/Chrome 运行时会以独占模式锁定 Cookie 数据库，
    通过 CreateFileW 的 FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE 标志绕过。

    Args:
        src: 源文件路径。
        dst: 目标文件路径。

    Returns:
        复制成功返回 True。
    """
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    GENERIC_READ = 0x80000000
    GENERIC_WRITE = 0x40000000
    FILE_SHARE_ALL = 0x7  # READ | WRITE | DELETE
    OPEN_EXISTING = 3
    CREATE_ALWAYS = 2
    INVALID_HANDLE_VALUE = wintypes.HANDLE(-1).value

    # 打开源文件（共享读写，绕过锁定）
    src_h = kernel32.CreateFileW(
        src, GENERIC_READ, FILE_SHARE_ALL, None, OPEN_EXISTING, 0, None
    )
    if src_h == INVALID_HANDLE_VALUE:
        return False

    try:
        # 创建目标文件
        dst_h = kernel32.CreateFileW(
            dst, GENERIC_WRITE, 0, None, CREATE_ALWAYS, 0, None
        )
        if dst_h == INVALID_HANDLE_VALUE:
            return False

        try:
            # 复制文件内容
            buf = (ctypes.c_char * 65536)()
            read = wintypes.DWORD(0)
            written = wintypes.DWORD(0)
            while True:
                if not kernel32.ReadFile(src_h, buf, 65536, ctypes.byref(read), None):
                    return False
                if read.value == 0:
                    break
                if not kernel32.WriteFile(dst_h, buf, read.value, ctypes.byref(written), None):
                    return False
            return True
        finally:
            kernel32.CloseHandle(dst_h)
    finally:
        kernel32.CloseHandle(src_h)


# ffmpeg 路径缓存：优先系统 PATH，其次 imageio-ffmpeg 自带二进制
_FFMPEG_PATH: Optional[str] = None
_FFMPEG_CHECKED = False


def _get_ffmpeg_path() -> str:
    """获取 ffmpeg 可执行文件路径。

    优先使用系统 PATH 中的 ffmpeg，其次使用 imageio-ffmpeg 包自带的二进制。
    结果缓存，避免重复检测。

    Returns:
        ffmpeg 路径字符串；不可用时返回空字符串。
    """
    global _FFMPEG_PATH, _FFMPEG_CHECKED
    if _FFMPEG_CHECKED:
        return _FFMPEG_PATH or ""

    _FFMPEG_CHECKED = True

    # 1. 检查系统 PATH
    import shutil
    sys_ffmpeg = shutil.which("ffmpeg")
    if sys_ffmpeg:
        _FFMPEG_PATH = sys_ffmpeg
        logger.info("使用系统 ffmpeg: %s", sys_ffmpeg)
        return sys_ffmpeg

    # 2. 尝试 imageio-ffmpeg 包
    try:
        import imageio_ffmpeg
        _FFMPEG_PATH = imageio_ffmpeg.get_ffmpeg_exe()
        logger.info("使用 imageio-ffmpeg: %s", _FFMPEG_PATH)
        return _FFMPEG_PATH
    except ImportError:
        logger.warning("imageio-ffmpeg 未安装，视频合并功能不可用")
    except Exception as e:
        logger.warning("获取 imageio-ffmpeg 失败: %s", e)

    return ""


class YtDlpDownloader:
    """yt-dlp 封装，提供解析与下载接口。

    每个实例仅在一个线程内使用，不可跨线程共享。
    由 Service 层创建并注入进度队列与取消信号。
    """

    def __init__(self, settings: Settings):
        self._settings = settings
        self._progress_queue: Optional[asyncio.Queue] = None
        self._last_push_time: float = 0.0
        self._canceled = False
        self._pause_event = threading.Event()
        self._pause_event.set()  # 初始为非暂停状态（set 表示允许执行）
        self._save_path: str = ""

    def set_progress_queue(self, queue: asyncio.Queue) -> None:
        """设置进度推送队列（由 Service 层注入）。"""
        self._progress_queue = queue

    def set_save_path(self, path: str) -> None:
        """设置任务级自定义保存路径（覆盖全局设置）。"""
        self._save_path = path

    def cancel(self) -> None:
        """标记任务取消，progress_hooks 回调检测后抛出异常终止下载。"""
        self._canceled = True
        # 确保暂停状态下也能被取消唤醒
        self._pause_event.set()
        logger.info("下载任务已标记取消")

    def pause(self) -> None:
        """暂停下载，progress_hooks 回调将阻塞等待恢复。"""
        self._pause_event.clear()
        logger.info("下载任务已暂停")

    def resume(self) -> None:
        """恢复下载。"""
        self._pause_event.set()
        logger.info("下载任务已恢复")

    @property
    def is_paused(self) -> bool:
        return not self._pause_event.is_set()

    def _build_opts(self, format_selector: Optional[str] = None, url: str = "") -> dict[str, Any]:
        """构建 yt-dlp 选项字典。"""
        s = self._settings
        # 组装请求头，针对目标站点补充 Referer
        headers = dict(_HTTP_HEADERS)
        if url:
            ref = _referer_for(url)
            if ref:
                headers["Referer"] = ref

        # 保存路径：优先任务级自定义，其次全局设置
        save_path = self._save_path or s.save_path
        opts: dict[str, Any] = {
            "outtmpl": f"{save_path}/{s.filename_template}",
            "quiet": True,
            "no_warnings": True,
            "noprogress": True,
            "retries": s.max_retries,
            "fragment_retries": s.max_retries,
            # 提取器级别重试（针对 JSON 解析失败等瞬时错误）
            "extractor_retries": 3,
            "noplaylist": True,
            # 浏览器级请求头，绕过 Bilibili 等站点的 412/403 反爬
            "http_headers": headers,
            # 使用现代 User-Agent，覆盖 yt-dlp 默认 UA
            "user_agent": _USER_AGENT,
            # 允许较宽松的 SSL 校验（部分代理环境需要）
            "nocheckcertificate": False,
            # ffmpeg 路径：优先系统 PATH，其次用 imageio-ffmpeg 自带二进制
            "ffmpeg_location": _get_ffmpeg_path(),
        }

        proxy = s.proxy.proxy_url
        if proxy:
            opts["proxy"] = proxy
        if format_selector:
            # 如果格式选择器需要合并（含 +）但 ffmpeg 不可用，回退到 best
            if "+" in format_selector and not _get_ffmpeg_path():
                logger.warning("ffmpeg 不可用，格式 %s 回退为 best", format_selector)
                opts["format"] = "best"
            else:
                opts["format"] = format_selector
        return opts

    def extract_formats(self, url: str) -> dict[str, Any]:
        """解析视频信息（同步方法，需通过 asyncio.to_thread 调用）。

        对 Bilibili 等站点的瞬时 JSON 解析失败自动重试（最多 3 次，间隔递增）。
        优先尝试浏览器 Cookie，失败则回退到手动获取 Bilibili 会话 Cookie。

        Args:
            url: 视频 URL。

        Returns:
            yt-dlp 原始信息字典。

        Raises:
            NetworkError: 网络访问失败。
            InvalidURLError: 视频不存在或链接无效。
            ProxyError: 代理连接失败。
        """
        opts = self._build_opts(url=url)
        max_parse_retries = 3
        last_error: Optional[Exception] = None
        tried_browser_cookies = False
        tried_bili_cookies = False

        for attempt in range(max_parse_retries):
            try:
                with yt_dlp.YoutubeDL(opts) as ydl:
                    return ydl.extract_info(url, download=False)
            except yt_dlp.utils.DownloadError as e:
                last_error = e
                raw_msg = strip_ansi(str(e))
                logger.warning("解析失败 [%s] 第 %d 次: %s", url, attempt + 1, raw_msg)

                # Cookie 数据库锁定 → 移除 cookiesfrombrowser，改为手动获取 Bilibili Cookie
                if "could not copy" in raw_msg.lower() and "cookie" in raw_msg.lower():
                    opts.pop("cookiesfrombrowser", None)
                    if not tried_bili_cookies and "bilibili.com" in url.lower():
                        cookie_str = _fetch_bilibili_cookies()
                        if cookie_str:
                            headers = opts.get("http_headers", {})
                            headers["Cookie"] = cookie_str
                            opts["http_headers"] = headers
                            tried_bili_cookies = True
                            logger.info("已注入 Bilibili 会话 Cookie，重试解析")
                            continue

                # 瞬时错误（JSON 解析失败、412 限流）可重试
                is_transient = any(
                    kw in raw_msg.lower()
                    for kw in ("failed to parse json", "jsondecode", "412", "unable to download json")
                )

                # 如果还没尝试过 Bilibili Cookie 且是瞬时错误，注入 Cookie 后重试
                if is_transient and not tried_bili_cookies and "bilibili.com" in url.lower():
                    cookie_str = _fetch_bilibili_cookies()
                    if cookie_str:
                        headers = opts.get("http_headers", {})
                        headers["Cookie"] = cookie_str
                        opts["http_headers"] = headers
                        tried_bili_cookies = True
                        logger.info("注入 Bilibili 会话 Cookie 后重试解析")
                        continue

                # 抖音需要新鲜 Cookie（ttwid）+ API 签名
                if "fresh cookies" in raw_msg.lower() and "douyin" in url.lower():
                    # 尝试用 Edge CDP 直接在页面中执行解析（绕过签名问题）
                    douyin_info = _fetch_douyin_info_via_cdp(url)
                    if douyin_info:
                        logger.info("通过 Edge CDP 直接解析抖音视频成功")
                        return douyin_info
                    # CDP 失败则尝试 Cookie 文件方式
                    cookie_str = _fetch_douyin_cookies()
                    if cookie_str and cookie_str != "__USE_BROWSER__":
                        cookie_file = _write_cookie_file(cookie_str, ".douyin.com")
                        if cookie_file:
                            opts["cookiefile"] = cookie_file
                            headers = opts.get("http_headers", {})
                            headers["Cookie"] = cookie_str
                            opts["http_headers"] = headers
                            logger.info("写入抖音 Cookie 文件后重试解析: %s", cookie_file)
                            continue

                if is_transient and attempt < max_parse_retries - 1:
                    delay = 2.0 * (attempt + 1)
                    logger.info("等待 %.1fs 后重试解析 [%s]", delay, url)
                    time.sleep(delay)
                    continue

                # 不可重试或重试耗尽，分类抛出
                friendly = translate_error(raw_msg)
                if "proxy" in raw_msg.lower():
                    raise ProxyError(friendly)
                if any(k in raw_msg.lower() for k in ("timed out", "connection", "unable to")):
                    raise NetworkError(friendly)
                raise InvalidURLError(friendly)
            except Exception as e:
                last_error = e
                logger.exception("解析异常 [%s]", url)
                raise NetworkError(f"解析失败：{e}")

        # 理论上不会到达
        raise NetworkError(f"解析失败（重试耗尽）：{last_error}")

    def download(self, url: str, format_selector: str, task_id: str) -> str:
        """执行下载（同步方法，需通过 asyncio.to_thread 调用）。

        对抖音视频使用 CDP 获取的直接 URL 下载，绕过 yt-dlp 的 Cookie 限制。

        Args:
            url: 视频 URL。
            format_selector: yt-dlp format 表达式。
            task_id: 任务 ID，用于进度消息标识。

        Returns:
            下载完成的文件路径。

        Raises:
            DownloadError: 下载失败。
            NetworkError: 网络异常。
            ProxyError: 代理异常。
        """
        # 抖音视频：用 CDP 获取的直接 URL 下载，绕过 yt-dlp Cookie 限制
        if "douyin.com" in url.lower() or "iesdouyin.com" in url.lower():
            filepath = self._download_douyin_direct(url, format_selector, task_id)
            if filepath:
                return filepath
            # CDP 失败则继续用 yt-dlp 尝试

        opts = self._build_opts(format_selector, url=url)
        opts["progress_hooks"] = [lambda d: self._progress_hook(d, task_id)]

        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                ydl.download([url])
                # 获取最终文件名
                info = ydl.extract_info(url, download=False)
                filepath = ""
                if info and "requested_downloads" in info:
                    requested = info["requested_downloads"]
                    if requested:
                        filepath = requested[0].get("filepath", "")
                if not filepath:
                    filepath = ydl.prepare_filename(info) if info else ""
            logger.info("下载完成 [task=%s]: %s", task_id, filepath)
            return filepath
        except yt_dlp.utils.DownloadError as e:
            raw_msg = str(e)
            friendly = translate_error(raw_msg)
            logger.warning("下载失败 [task=%s]: %s", task_id, raw_msg)
            if "proxy" in raw_msg.lower():
                raise ProxyError(friendly)
            if any(k in raw_msg.lower() for k in ("timed out", "connection")):
                raise NetworkError(friendly)
            raise DownloadError(friendly, retryable=True)
        except Exception as e:
            logger.exception("下载异常 [task=%s]", task_id)
            raise NetworkError(f"下载异常：{e}")

    def _download_douyin_direct(self, url: str, format_selector: str, task_id: str) -> str:
        """抖音视频直接下载：通过 CDP 获取视频 URL，用 requests 下载。

        Args:
            url: 抖音视频 URL。
            format_selector: 格式选择器（best 或指定格式）。
            task_id: 任务 ID。

        Returns:
            下载文件路径，失败返回空字符串。
        """
        import os
        import re
        import requests

        try:
            # 1. 通过 CDP 获取视频信息
            info = _fetch_douyin_info_via_cdp(url)
            if not info or not info.get("formats"):
                logger.warning("CDP 获取抖音视频信息失败")
                return ""

            # 2. 选择最佳格式（取第一个格式，通常是最好的）
            fmt = info["formats"][0]
            video_url = fmt.get("url", "")
            if not video_url:
                return ""

            # 3. 确定保存路径
            save_path = self._save_path or self._settings.save_path
            title = info.get("title", "douyin_video")
            # 清理文件名中的非法字符
            safe_title = re.sub(r'[\\/:*?"<>|]', "_", title)
            filename = f"{safe_title}.mp4"
            os.makedirs(save_path, exist_ok=True)
            filepath = os.path.join(save_path, filename)

            # 4. 用 requests 下载视频，带 Referer 头
            logger.info("开始下载抖音视频 [task=%s]: %s", task_id, filepath)
            headers = {
                "User-Agent": _USER_AGENT,
                "Referer": "https://www.douyin.com/",
                "Accept-Language": "zh-CN,zh;q=0.9",
            }
            proxy = self._settings.proxy.proxy_url
            proxies = {"http": proxy, "https": proxy} if proxy else None

            resp = requests.get(video_url, headers=headers, stream=True, timeout=60, proxies=proxies)
            resp.raise_for_status()

            total = int(resp.headers.get("content-length", 0))
            downloaded = 0
            self._last_push_time = 0.0

            with open(filepath, "wb") as f:
                for chunk in resp.iter_content(chunk_size=65536):
                    if self._canceled:
                        raise yt_dlp.utils.DownloadError("用户取消下载")
                    if self.is_paused:
                        self._pause_event.wait()
                    if self._canceled:
                        raise yt_dlp.utils.DownloadError("用户取消下载")

                    if chunk:
                        f.write(chunk)
                        downloaded += len(chunk)

                        # 节流推送进度
                        now = time.monotonic()
                        if now - self._last_push_time >= _PROGRESS_THROTTLE:
                            self._last_push_time = now
                            pct = (downloaded / total * 100) if total else 0
                            if self._progress_queue:
                                try:
                                    self._progress_queue.put_nowait({
                                        "type": "progress",
                                        "task_id": task_id,
                                        "data": {
                                            "percentage": round(pct, 1),
                                            "speed": 0,
                                            "eta": 0,
                                            "downloaded_bytes": downloaded,
                                            "total_bytes": total or None,
                                        },
                                    })
                                except Exception:
                                    pass

            # 推送完成
            if self._progress_queue:
                try:
                    self._progress_queue.put_nowait({
                        "type": "progress",
                        "task_id": task_id,
                        "data": {
                            "percentage": 100.0,
                            "speed": 0,
                            "eta": 0,
                            "downloaded_bytes": downloaded,
                            "total_bytes": total or None,
                        },
                    })
                except Exception:
                    pass

            logger.info("抖音视频下载完成 [task=%s]: %s (%.1f MB)", task_id, filepath, downloaded / 1024 / 1024)
            return filepath

        except yt_dlp.utils.DownloadError:
            raise
        except Exception as e:
            logger.warning("抖音直接下载失败: %s", e)
            return ""

    def _progress_hook(self, d: dict[str, Any], task_id: str) -> None:
        """yt-dlp 进度回调（在线程池线程执行）。

        检测取消信号、阻塞暂停、节流推送进度到 asyncio.Queue。
        """
        # 取消检测
        if self._canceled:
            raise yt_dlp.utils.DownloadError("用户取消下载")

        # 暂停阻塞：等待恢复或取消
        if self.is_paused:
            self._pause_event.wait()

        if self._canceled:
            raise yt_dlp.utils.DownloadError("用户取消下载")

        status = d.get("status")
        now = time.monotonic()

        if status == "downloading":
            # 节流：距上次推送不足 500ms 则跳过
            if now - self._last_push_time < _PROGRESS_THROTTLE:
                return
            self._last_push_time = now
            self._push_progress(d, task_id)
        elif status == "finished":
            # 下载分片完成，推送 100%
            self._last_push_time = now
            self._push_progress(d, task_id, finished=True)

    def _push_progress(
        self, d: dict[str, Any], task_id: str, finished: bool = False
    ) -> None:
        """封装进度数据放入 asyncio.Queue（线程安全）。"""
        if not self._progress_queue:
            return

        total = d.get("total_bytes") or d.get("total_bytes_estimate")
        downloaded = d.get("downloaded_bytes", 0)
        percentage = (downloaded / total * 100) if total else 0

        message = {
            "type": "progress",
            "task_id": task_id,
            "data": {
                "percentage": round(percentage, 1),
                "speed": d.get("speed", 0) or 0,
                "eta": d.get("eta", 0) or 0,
                "downloaded_bytes": downloaded,
                "total_bytes": total,
            },
        }
        if finished:
            message["data"]["percentage"] = 100.0

        try:
            self._progress_queue.put_nowait(message)
        except Exception as e:
            logger.debug("进度队列写入失败 [task=%s]: %s", task_id, e)
