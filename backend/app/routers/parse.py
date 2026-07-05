"""URL 解析路由。

POST /api/parse — 解析视频 URL，返回所有可用格式。
"""
import logging

from fastapi import APIRouter, HTTPException, Request

from app.core.exceptions import (
    DownloadToolError,
    InvalidURLError,
    NetworkError,
    ParseError,
    ProxyError,
)
from app.models.schemas import ParseRequest, ParseResponse

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/parse", response_model=ParseResponse, summary="解析视频 URL")
async def parse_url(req: ParseRequest, request: Request):
    """解析视频 URL，返回视频元信息与全部可选格式。

    错误状态码：
    - 400: URL 为空或格式无效
    - 422: 视频不存在或无法解析
    - 502: 代理连接失败
    - 504: 网络超时
    """
    url = req.url.strip()
    if not url:
        raise HTTPException(status_code=400, detail="URL 不能为空")
    if not (url.startswith("http://") or url.startswith("https://")):
        raise HTTPException(status_code=400, detail="URL 必须以 http:// 或 https:// 开头")

    parse_service = request.app.state.parse_service

    try:
        video_info = await parse_service.parse(url)
    except ProxyError as e:
        logger.warning("解析时代理失败: %s", e.message)
        raise HTTPException(status_code=502, detail=e.message)
    except InvalidURLError as e:
        logger.warning("解析时 URL 无效: %s", e.message)
        raise HTTPException(status_code=422, detail=e.message)
    except (NetworkError, ParseError) as e:
        logger.warning("解析失败: %s", e.message)
        # 网络超时/解析失败统一归到 504
        raise HTTPException(status_code=504, detail=e.message)
    except DownloadToolError as e:
        logger.error("解析未预期错误: %s", e.message)
        raise HTTPException(status_code=422, detail=e.message)
    except Exception as e:
        logger.exception("解析未知异常")
        raise HTTPException(status_code=500, detail=f"解析失败：{e}")

    return ParseResponse(video_info=video_info)
