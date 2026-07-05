"""任务列表查询路由。

GET /api/tasks      — 获取所有任务列表
GET /api/tasks/{id} — 获取单个任务详情
"""
import logging

from fastapi import APIRouter, HTTPException, Request

from app.core.exceptions import TaskNotFoundError
from app.models.schemas import TaskInfo, TaskListResponse

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/tasks", response_model=TaskListResponse, summary="获取所有任务列表")
async def list_tasks(request: Request):
    """返回全部下载任务的当前状态。"""
    service = getattr(request.app.state, "download_service", None)
    if service is None:
        raise HTTPException(status_code=503, detail="下载服务未就绪")

    tasks = service.get_all_tasks()
    return TaskListResponse(tasks=tasks, total=len(tasks))


@router.get("/tasks/{task_id}", response_model=TaskInfo, summary="获取单个任务详情")
async def get_task(task_id: str, request: Request):
    """返回指定任务的详情。"""
    service = getattr(request.app.state, "download_service", None)
    if service is None:
        raise HTTPException(status_code=503, detail="下载服务未就绪")

    info = service.get_task(task_id)
    if info is None:
        raise HTTPException(status_code=404, detail=TaskNotFoundError(task_id).message)
    return info
