"""下载任务管理路由。

POST   /api/download          — 创建下载任务
DELETE /api/download/{task_id} — 取消并删除任务
PATCH  /api/download/{task_id} — 暂停 / 恢复任务
POST   /api/download/{task_id}/retry — 重试已失败任务
"""
import logging

from fastapi import APIRouter, HTTPException, Request

from app.core.exceptions import DownloadToolError, TaskNotFoundError
from app.models.schemas import (
    DownloadRequest,
    DownloadResponse,
    PatchTaskRequest,
    TaskStatus,
)

logger = logging.getLogger(__name__)

router = APIRouter()


def _get_service(request: Request):
    """从应用状态获取下载服务，缺失时返回 503。"""
    service = getattr(request.app.state, "download_service", None)
    if service is None:
        raise HTTPException(status_code=503, detail="下载服务未就绪")
    return service


@router.post("/download", response_model=DownloadResponse, summary="创建下载任务")
async def create_download(req: DownloadRequest, request: Request):
    """创建下载任务，返回 task_id 与初始状态。"""
    url = req.url.strip()
    if not url:
        raise HTTPException(status_code=400, detail="URL 不能为空")
    if not req.format_selector.strip():
        raise HTTPException(status_code=400, detail="格式选择不能为空")

    service = _get_service(request)
    try:
        save_path = req.save_path or ""
        task_id = await service.create_task(
            url, req.format_selector.strip(), save_path,
            title=req.title or "", thumbnail=req.thumbnail or "",
        )
    except DownloadToolError as e:
        raise HTTPException(status_code=400, detail=e.message)
    except Exception as e:
        logger.exception("创建下载任务失败")
        raise HTTPException(status_code=500, detail=f"创建任务失败：{e}")

    return DownloadResponse(task_id=task_id, status=TaskStatus.WAITING)


@router.delete("/download/{task_id}", response_model=DownloadResponse, summary="取消并删除任务")
async def cancel_download(task_id: str, request: Request):
    """取消指定下载任务（进行中则终止，已终态则直接返回取消状态）。"""
    service = _get_service(request)
    try:
        await service.cancel_task(task_id)
    except TaskNotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message)
    except DownloadToolError as e:
        raise HTTPException(status_code=400, detail=e.message)

    return DownloadResponse(task_id=task_id, status=TaskStatus.CANCELED)


@router.patch("/download/{task_id}", response_model=DownloadResponse, summary="暂停或恢复任务")
async def patch_download(task_id: str, body: PatchTaskRequest, request: Request):
    """暂停或恢复下载任务。

    请求体 action: pause | resume
    """
    action = body.action.strip().lower()
    if action not in ("pause", "resume"):
        raise HTTPException(status_code=400, detail="action 必须为 pause 或 resume")

    service = _get_service(request)
    try:
        if action == "pause":
            ok = await service.pause_task(task_id)
            status = TaskStatus.PAUSED
        else:
            ok = await service.resume_task(task_id)
            status = TaskStatus.DOWNLOADING
    except TaskNotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message)
    except DownloadToolError as e:
        raise HTTPException(status_code=400, detail=e.message)

    if not ok:
        # 状态不允许该操作
        raise HTTPException(
            status_code=409,
            detail=f"当前任务状态不允许 {action} 操作",
        )

    return DownloadResponse(task_id=task_id, status=status)


@router.post("/download/{task_id}/retry", response_model=DownloadResponse, summary="重试失败任务")
async def retry_download(task_id: str, request: Request):
    """重试已失败的下载任务。"""
    service = _get_service(request)
    try:
        ok = await service.retry_task(task_id)
    except TaskNotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message)
    except DownloadToolError as e:
        raise HTTPException(status_code=400, detail=e.message)

    if not ok:
        raise HTTPException(status_code=409, detail="仅失败任务可重试")

    return DownloadResponse(task_id=task_id, status=TaskStatus.WAITING)


@router.delete("/download/{task_id}/purge", response_model=dict, summary="删除任务记录")
async def delete_download(task_id: str, request: Request):
    """从任务列表中删除指定任务（进行中先取消）。"""
    service = _get_service(request)
    try:
        ok = await service.delete_task(task_id)
    except TaskNotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message)
    except DownloadToolError as e:
        raise HTTPException(status_code=400, detail=e.message)

    return {"task_id": task_id, "deleted": ok}
