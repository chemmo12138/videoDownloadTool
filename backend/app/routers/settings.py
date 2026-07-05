"""应用设置路由。

GET /api/settings — 获取当前设置
PUT /api/settings — 更新设置（整体替换）
"""
import logging

from fastapi import APIRouter, HTTPException, Request
from pydantic import ValidationError

from app.models.schemas import SettingsModel

logger = logging.getLogger(__name__)

router = APIRouter()


def _get_settings(request: Request):
    """从应用状态获取配置管理单例。"""
    settings = getattr(request.app.state, "settings", None)
    if settings is None:
        raise HTTPException(status_code=503, detail="配置服务未就绪")
    return settings


@router.get("/settings", response_model=SettingsModel, summary="获取应用设置")
async def get_settings(request: Request):
    """返回当前应用设置（代理、保存路径、并发数、重试等）。"""
    settings = _get_settings(request)
    return settings.data


@router.put("/settings", response_model=SettingsModel, summary="更新应用设置")
async def update_settings(body: SettingsModel, request: Request):
    """整体替换并持久化应用设置，返回更新后的完整设置。

    若 max_concurrent 发生变化，会同步调整下载服务的并发信号量。
    """
    settings = _get_settings(request)
    try:
        settings.replace(body)
    except ValidationError as e:
        raise HTTPException(status_code=422, detail=e.errors())
    except Exception as e:
        logger.exception("更新设置失败")
        raise HTTPException(status_code=500, detail=f"保存设置失败：{e}")

    # 若并发数变化，尝试同步服务层信号量
    service = getattr(request.app.state, "download_service", None)
    if service is not None:
        try:
            service.update_concurrency(body.max_concurrent)
        except AttributeError:
            # 服务层未实现该方法时忽略
            pass
        except Exception as e:
            logger.warning("同步并发信号量失败: %s", e)

    logger.info("设置已更新: max_concurrent=%d", body.max_concurrent)
    return settings.data
