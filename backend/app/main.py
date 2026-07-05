"""FastAPI 应用入口。

注册中间件、生命周期事件、路由与 WebSocket 端点。
路由模块在后续阶段实现，此处采用条件注册：模块存在则挂载，否则跳过并记录警告，
保证骨架阶段即可启动并访问健康检查端点。
"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config.settings import Settings
from app.utils.logger import setup_logging
from app.utils.ws_manager import WSManager

logger = logging.getLogger(__name__)

# 前端开发服务器来源
_ALLOWED_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期：初始化日志、配置、WebSocket 管理器与服务层。"""
    setup_logging()
    logger.info("应用启动中...")

    settings_instance = Settings()
    ws_manager = WSManager()

    app.state.settings = settings_instance
    app.state.ws = ws_manager

    # 服务层初始化
    try:
        from app.services.parse_service import ParseService
        from app.services.download_service import DownloadService

        app.state.parse_service = ParseService(settings_instance)
        app.state.download_service = DownloadService(settings_instance, ws_manager)
        logger.info("服务层已初始化")
    except ImportError as e:
        logger.warning("服务层模块导入失败，跳过初始化: %s", e, exc_info=True)
    except Exception as e:
        logger.exception("服务层初始化失败: %s", e)

    logger.info("应用启动完成")
    yield
    logger.info("应用关闭")


app = FastAPI(
    title="万能视频下载器",
    version="1.0.0",
    description="基于 FastAPI + yt-dlp 的万能视频下载器后端",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health", tags=["系统"])
async def health_check():
    """健康检查端点，用于确认后端服务存活。"""
    ws_count = 0
    if hasattr(app.state, "ws"):
        ws_count = app.state.ws.connection_count
    return {
        "status": "ok",
        "service": "video-download-tool",
        "version": "1.0.0",
        "ws_connections": ws_count,
    }


def _register_routers() -> None:
    """条件注册路由模块。

    后续阶段实现的 routers 模块存在则挂载，否则跳过。
    这样骨架阶段即可启动，添加路由后无需修改 main.py。
    """
    router_modules = [
        ("app.routers.parse", "parse", "/api", "解析"),
        ("app.routers.download", "download", "/api", "下载"),
        ("app.routers.tasks", "tasks", "/api", "任务"),
        ("app.routers.settings", "settings", "/api", "设置"),
        ("app.routers.ws", "ws", "", "WebSocket"),
    ]
    for module_path, attr, prefix, tag in router_modules:
        try:
            import importlib

            module = importlib.import_module(module_path)
            router = getattr(module, "router")
            app.include_router(router, prefix=prefix, tags=[tag])
            logger.info("已注册路由: %s (prefix=%s)", module_path, prefix or "/")
        except ImportError:
            logger.warning("路由模块未实现，跳过: %s（骨架阶段正常）", module_path)
        except AttributeError:
            logger.warning("路由模块 %s 缺少 router 属性，跳过", module_path)


_register_routers()
