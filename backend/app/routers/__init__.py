"""路由层包。

各模块暴露 module 级 `router`，由 main.py 条件注册：
- parse:    URL 解析
- download: 下载任务管理（创建/取消/暂停/恢复/删除/重试）
- tasks:    任务列表查询
- settings: 应用设置读写
- ws:       WebSocket 实时推送端点
"""
