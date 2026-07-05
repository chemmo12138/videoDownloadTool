# 万能视频下载器 VideoDownloader

> 基于 Vue3 + FastAPI + yt-dlp 的前后端分离视频下载器，支持 1000+ 网站，深色主题现代化界面。

## 功能特性

- **URL 解析与格式选择**：输入视频 URL，自动解析所有可用格式（分辨率、扩展名、大小、编码），快捷选项 + 详细表格
- **批量下载管理**：多 URL 批量下载，下载列表可视化管理（暂停/继续/取消/重试/删除）
- **实时进度展示**：WebSocket 实时推送进度百分比、下载速度、已下载大小、ETA、状态标签
- **代理设置**：支持 HTTP/SOCKS5 代理，可启用/禁用，支持代理认证
- **自定义保存路径**：自定义下载目录与文件名模板
- **完成通知**：下载完成触发浏览器系统通知 + 应用内 Toast
- **异常处理**：网络中断自动重试（指数退避）、链接失效检测、yt-dlp 异常全面捕获、用户友好错误提示
- **非阻塞 UI**：后端线程池执行 yt-dlp 不阻塞事件循环，前端 WebSocket 异步接收进度

## 技术栈

| 层级 | 技术 |
| --- | --- |
| 前端框架 | Vue 3 + TypeScript + Vite |
| UI 组件 | TDesign Vue Next |
| CSS 框架 | Tailwind CSS |
| 状态管理 | Pinia |
| HTTP 客户端 | axios |
| 实时通信 | WebSocket |
| 图标 | lucide-vue-next |
| 后端框架 | FastAPI + uvicorn |
| 下载引擎 | yt-dlp |
| 数据校验 | Pydantic |
| Python | 3.10+（推荐 3.13） |

## 目录结构

```
videoDownloadTool/
├── docs/技术方案文档.md          # 完整技术方案
├── backend/                     # 后端服务
│   ├── app/
│   │   ├── main.py              # FastAPI 入口
│   │   ├── routers/             # 路由层（parse/download/tasks/settings/ws）
│   │   ├── services/            # 服务层（parse_service/download_service）
│   │   ├── core/                # 核心引擎（downloader/parser/exceptions）
│   │   ├── models/schemas.py    # Pydantic 模型
│   │   ├── config/settings.py   # 配置管理
│   │   └── utils/               # 日志、WebSocket 管理
│   ├── requirements.txt
│   └── run.py
├── frontend/                    # 前端应用
│   ├── src/
│   │   ├── views/HomeView.vue   # 主页面
│   │   ├── components/          # 组件
│   │   ├── stores/              # Pinia 状态
│   │   ├── api/                 # axios 封装
│   │   ├── composables/         # WebSocket 组合式函数
│   │   ├── types/               # TypeScript 类型
│   │   └── styles/              # 全局样式
│   ├── vite.config.ts
│   └── package.json
├── README.md
└── start.bat                    # Windows 一键启动
```

## 环境要求

- **Python** 3.10+（推荐 3.13）
- **Node.js** 18+（推荐 20 LTS）
- **npm** 9+

## 快速开始

### 方式一：一键启动（Windows）

双击 `start.bat`，会自动启动前后端并打开浏览器。

### 方式二：手动启动

**1. 启动后端**

```bash
cd backend
python -m pip install -r requirements.txt
python run.py
# 服务运行于 http://localhost:8000
# API 文档：http://localhost:8000/docs
```

**2. 启动前端**

```bash
cd frontend
npm install
npm run dev
# 开发服务器：http://localhost:5173
```

**3. 访问应用**

浏览器打开 `http://localhost:5173`，输入视频 URL 即可使用。

## 系统架构

```
┌──────────────────────────────────────────────┐
│            Frontend (Vue3 + Vite)            │
│   Views ↔ Stores ↔ API(axios) + WS(Client)  │
└──────────────────┬───────────────────────────┘
                   │ HTTP REST + WebSocket
┌──────────────────▼───────────────────────────┐
│            Backend (FastAPI)                  │
│  Routers → Services → Core → yt-dlp(线程池)  │
└──────────────────────────────────────────────┘
```

### 线程模型

yt-dlp 为同步阻塞库，通过 `asyncio.to_thread()` 放入线程池执行，不阻塞 FastAPI 事件循环。每个任务创建独立的 `YoutubeDL` 实例（不可跨线程共享）。进度回调通过 `asyncio.Queue` 跨线程传递到事件循环，再经 WebSocket 推送前端，推送节流 500ms。

### 任务状态流转

```
waiting → downloading → completed
              ↓              ↑
            paused ─────────┘
              ↓
            failed → (重试) → downloading
              ↓
            canceled
```

## REST API

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/parse` | 解析视频 URL，返回格式列表 |
| POST | `/api/download` | 创建下载任务 |
| DELETE | `/api/download/{task_id}` | 取消任务 |
| PATCH | `/api/download/{task_id}` | 暂停/恢复任务 |
| POST | `/api/download/{task_id}/retry` | 重试失败任务 |
| DELETE | `/api/download/{task_id}/purge` | 删除任务记录 |
| GET | `/api/tasks` | 获取所有任务列表 |
| GET | `/api/tasks/{task_id}` | 获取单个任务详情 |
| GET | `/api/settings` | 获取设置 |
| PUT | `/api/settings` | 更新设置 |
| GET | `/ws` | WebSocket 实时推送端点 |
| GET | `/api/health` | 健康检查 |

## WebSocket 消息协议

```json
{
  "type": "progress | status | error | complete",
  "task_id": "uuid",
  "data": { ... }
}
```

- `progress`：进度更新（percentage/speed/eta/downloaded_bytes/total_bytes）
- `status`：状态变更（status/title/thumbnail）
- `error`：错误（message/retryable）
- `complete`：完成（filepath）

## 配置

应用配置持久化于 `~/.video_download_tool/config.json`，包含：

- 代理配置（类型/地址/端口/认证）
- 保存路径与文件名模板
- 最大并发数（1-10）
- 重试次数与间隔

可在应用内设置对话框修改，自动写回磁盘。

## 生产部署

```bash
# 构建前端静态文件
cd frontend && npm run build
# 将 dist 内容托管到后端 static 目录
```

## 许可

仅供学习交流使用，请遵守当地法律法规与各视频网站服务条款。
