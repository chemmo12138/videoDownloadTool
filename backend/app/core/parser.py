"""格式解析器：将 yt-dlp extract_info 原始结果结构化为 VideoInfo。

负责提取视频元信息与格式列表，过滤无效条目，按清晰度排序，
便于前端展示与选择。
"""
import logging
from typing import Any

from app.core.exceptions import ParseError
from app.models.schemas import FormatInfo, VideoInfo

logger = logging.getLogger(__name__)


class FormatParser:
    """将 yt-dlp extract_info 返回的 dict 结构化为 VideoInfo 模型。

    解析逻辑：
    1. 提取视频元信息（标题、上传者、时长、缩略图、URL）
    2. 遍历 formats 列表，转译为 FormatInfo
    3. 过滤掉无 format_id 的无效条目
    4. 按 height 降序排序（纯音频排最后）
    """

    def parse(self, raw_info: dict[str, Any]) -> VideoInfo:
        """解析 yt-dlp 返回的原始信息字典。

        Args:
            raw_info: yt-dlp YoutubeDL.extract_info() 返回的 dict。

        Returns:
            结构化的 VideoInfo 对象。

        Raises:
            ParseError: 解析过程发生异常。
        """
        try:
            formats = self._parse_formats(raw_info.get("formats", []))
            video_info = VideoInfo(
                title=raw_info.get("title") or "未知标题",
                uploader=raw_info.get("uploader") or raw_info.get("channel") or "未知",
                duration=int(raw_info.get("duration") or 0),
                thumbnail=raw_info.get("thumbnail") or "",
                webpage_url=raw_info.get("webpage_url") or raw_info.get("original_url") or "",
                formats=formats,
            )
            logger.info(
                "解析视频成功: %s, 共 %d 个格式",
                video_info.title, len(formats),
            )
            return video_info
        except ParseError:
            raise
        except Exception as e:
            logger.exception("格式解析失败")
            raise ParseError(f"解析格式信息失败: {e}")

    def _parse_formats(self, raw_formats: list[dict[str, Any]]) -> list[FormatInfo]:
        """转译原始格式列表为 FormatInfo 列表，过滤无效条目并排序。"""
        result: list[FormatInfo] = []
        for f in raw_formats:
            format_id = f.get("format_id")
            if not format_id:
                continue  # 跳过无 ID 的无效条目
            try:
                result.append(self._parse_single_format(f))
            except Exception as e:
                logger.debug("跳过格式 %s: %s", format_id, e)

        # 按 height 降序排序，纯音频（height 为 None）排最后
        result.sort(key=lambda x: (x.height or 0), reverse=True)
        return result

    def _parse_single_format(self, f: dict[str, Any]) -> FormatInfo:
        """解析单个格式条目。"""
        filesize = f.get("filesize") or f.get("filesize_approx")
        return FormatInfo(
            format_id=str(f.get("format_id", "")),
            ext=f.get("ext", ""),
            resolution=f.get("resolution", "") or self._build_resolution(f),
            height=f.get("height"),
            fps=f.get("fps"),
            vcodec=f.get("vcodec", "none"),
            acodec=f.get("acodec", "none"),
            filesize=filesize,
            filesize_approx=f.get("filesize_approx"),
            tbr=f.get("tbr"),
            note=f.get("format_note", "") or "",
        )

    @staticmethod
    def _build_resolution(f: dict[str, Any]) -> str:
        """当 resolution 字段缺失时，从 width/height 组装。"""
        w = f.get("width")
        h = f.get("height")
        if w and h:
            return f"{w}x{h}"
        if h:
            return f"{h}p"
        return "audio only" if f.get("acodec") != "none" and f.get("vcodec") == "none" else ""
