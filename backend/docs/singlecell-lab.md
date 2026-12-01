# 单细胞实验室接入

CWMDA 的“单细胞实验室”菜单嵌入 SinglecellLab，仅管理员（`is_superuser`）可见和访问。
普通用户即使仍有旧菜单授权或接入 Cookie，也不能通过该入口访问页面、API 或下载。
科学计算、运行目录和任务进程仍由 SinglecellLab 管理。

## 访问链路

- 系统路由：`/#/analysis/singlecell-lab`。
- 登录接入：`POST /api/v1/singlecell-lab/session`，使用现有 Bearer 令牌。
- 页面、API、报告及下载：`/singlecell-lab/`，CWMDA 校验限定路径的 HttpOnly Cookie 后转发。
- 固定上游：`http://127.0.0.1:18574`，只接受 CWMDA 代理。
- 免登录共享入口：`http://172.30.10.216:18574/`，开放历史任务与匿名新任务，不能访问 CWMDA 私有任务。
- 内部凭据：`SINGLECELL_LAB_PROXY_TOKEN_FILE`，默认为
  `/home/ztt/development/SinglecellLab/work/runtime/service/cwmda-proxy.key`。
  文件只需由运行两套服务的用户读取，权限设为 `0600`，不进入源码仓库。

接入 Cookie 使用同一个 CWMDA 访问令牌，期限不超过原令牌。退出登录使 Redis
会话失效并清除 Cookie。主页面刷新令牌时重新同步 Cookie，同一用户的实验表单保留；
更换账号或退出登录会清空原嵌入页面。

Nginx 和开发代理必须保留浏览器 `Host`，用于校验写请求的同源 `Origin`。
代理不转发客户端的身份头、Bearer 或 Cookie，仅发送已验证的用户身份和内部凭据。
大文件按流转发，HTML 报告继续使用原有沙箱限制。

## 任务权限

新任务的 `owner_id` 保存在原有请求 JSON，由服务端身份决定。生成和 FASTQ 校准均采用
相同规则，启动中的任务从 `work/runtime/service/<run-id>.json` 读取归属。

- 普通用户：查看、下载、删除和分析自己的任务。
- 管理员：额外查看、下载其他用户及无归属的历史任务。
- 历史任务保持原样，不自动指定所有者。
- 共享入口以独立监听器识别匿名请求，忽略客户端身份头；匿名新任务的 `owner_id=0`。
  两个入口使用同一服务进程，任务锁与执行状态一致。
- 普通用户的 FASTQ 校准输入限于自己的任务产物；管理员保留服务器目录输入。
- 单次下载链接绑定申请用户，仍需有效登录才能领取。

菜单由迁移 `f1a2b3c4d5e6` 创建；后续迁移 `f2b3c4d5e6f7` 移除普通角色的授权。
侧边栏和接入接口始终校验管理员身份。上线后清理受影响用户的权限缓存；已打开的
浏览器刷新页面即可更新菜单。旧 `18574` 免登录共享入口保持原有范围。

## 部署与验证

1. 备份两套前端产物、CWMDA 的 Nginx 配置和菜单记录，确认 SinglecellLab 的活动任务。
2. 在隔离输出目录构建两个前端，运行网关、任务隔离、菜单迁移和页面集成测试。
3. 创建内部凭据文件，通过 `alembic upgrade head` 注册菜单，刷新相关角色的用户缓存。
4. 使用 SinglecellLab 的 `scripts/maintenance/start-server.sh` 启动回环代理及内网共享两个监听器。
   正在执行科学任务时，先核对进程归属，不能直接停止其进程组。
5. 更新前端产物，重启 CWMDA API，验证 `nginx -t` 后重载 Nginx。
6. 检查 CWMDA 入口的匿名页面/API 拒绝访问，登录后菜单、报告及下载可用，跨用户请求被拒绝，
   退出登录后原 Cookie 失效；原 `18574` 地址无需登录，但只能列出和操作共享任务。

关闭浏览器不会停止已提交的计算。接入失败时返回明确错误，不自动重复提交或删除请求。
