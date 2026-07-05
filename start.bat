@echo off
chcp 65001 >nul
title VideoDownloader 一键启动

echo ============================================
echo   万能视频下载器 VideoDownloader 一键启动
echo ============================================
echo.

echo [1/2] 启动后端服务 (端口 8000)...
start "VideoDownloader Backend" cmd /k "cd /d %~dp0backend && python run.py"

echo [2/2] 启动前端开发服务器 (端口 5173)...
start "VideoDownloader Frontend" cmd /k "cd /d %~dp0frontend && npm run dev"

echo.
echo 正在等待服务启动...
timeout /t 5 >nul

echo 正在打开浏览器...
start http://localhost:5173

echo.
echo ============================================
echo   启动完成！
echo   前端: http://localhost:5173
echo   后端: http://localhost:8000
echo   API 文档: http://localhost:8000/docs
echo ============================================
echo.
echo 关闭对应窗口即可停止服务。
pause
