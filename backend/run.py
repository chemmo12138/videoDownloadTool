"""后端启动脚本。

使用 uvicorn 启动 FastAPI 应用，监听 0.0.0.0:8000。
开发模式开启 auto-reload。
"""
import uvicorn


def main() -> None:
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info",
    )


if __name__ == "__main__":
    main()
