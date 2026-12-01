# CWMDA

本仓库统一管理 CWMDA 的后端和前端，从此提交起记录开发历史。后端开发和环境配置见 [后端说明](backend/README.md)，前端在 [frontend/](frontend/) 中，使用 pnpm 工作区。

## 初始版本来源

| 目录 | 来源仓库 | 分支 | 源提交 |
| --- | --- | --- | --- |
| `backend/` | [Todzhu/fba_backend](https://github.com/Todzhu/fba_backend) | `cwmda` | `c165a5a02142b1ca63332c0349a19c88678c3ffb` |
| `frontend/` | [Todzhu/fba_fronted](https://github.com/Todzhu/fba_fronted) | `cwmda` | `d1006f6f7d9f11e50b10fdd025eaf5935f9ae8f7` |

初始提交来自上述 Git 快照。部署模板中的 JWT 签名密钥已移除。使用后端 Compose 部署前，复制 `backend/deploy/backend/docker-compose/.env.server.example` 为同目录下的 `.env.server`，设置独立生成的 `TOKEN_SECRET_KEY`，并按部署环境配置服务连接和密码。宿主机部署使用自己的私有配置。外置分析数据、报告模板和科学运行环境需要由部署环境提供。
