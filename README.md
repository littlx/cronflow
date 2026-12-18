# CronFlow

> 单进程任务调度 + API 数据同步中心 (FastAPI + asyncio + SQLite + Vue3)

> 服务于 3 人内网, 极简部署: **1 个 systemd 服务** + **1 个 SQLite 文件**, 前端打包后由 FastAPI 的 StaticFiles 托管, 单端口同域提供 API、WebSocket、SPA。

## 特性

- **统一任务抽象**: python 任务 (`@register_task` 装饰函数, 参数自省) + curl 任务 (表单创建, JSON 缓存)
- **单进程调度**: asyncio 循环 + croniter, DB 为真相源, 无 Celery / Redis / 外部 broker
- **执行鲁棒**: 协程池 + 幂等表 + 指数退避重试 + 4xx 终态不重试 + 超时可配 + 崩溃 reconciliation
- **实时推送**: socketio 进程内 manager, 自动重连, 组件卸载时自动清理监听
- **可观测**: structlog 结构化日志 + Prometheus `/metrics` + 任务滚动文件日志（前端可查看）
- **可插拔通知**: Notifier 协议 + Webhook 实现, 新增短信/邮件/钉钉/企微只加一个文件
- **同端口同域**: 前端 dist 由 FastAPI StaticFiles 托管, 无需 nginx, Vue Router HTML5 history 由 SPA fallback 兜底
- **认证预留**: 路由统一 `Depends(get_current_user)`, 首版放行, 接 JWT 时仅改 security.py

## 架构

```
                         浏览器
                            │
                       (单一域名)
                            │
                ┌───────────▼───────────────┐
                │  uvicorn (FastAPI)         │
                │  ┌──────────────────────┐  │
                │  │  /api/*       REST   │  │
                │  │  /socket.io/* WS     │  │
                │  │  /metrics     prom   │  │
                │  │  /assets/*    static │  │
                │  │  /{any}       SPA    │  │ ← Vue Router history 兜底
                │  └──────────────────────┘  │
                │                            │
                │  内部: scheduler loop +    │
                │       executor 协程池 +    │
                │       socketio 内存 mgr    │
                │                            │
                │       SQLite WAL           │
                │       cronflow.db          │
                └────────────────────────────┘
                            │
                       systemd
```

## 本地开发

需 Python >=3.11 + Node >=20。

```bash
# 一次性安装依赖
make install              # 后端 venv + 前端 npm

# 起后端 (uvicorn :8123)
make dev

# 另开终端起前端 dev server (vite :5173, proxy /api /socket.io 到 :8123)
make dev-frontend
```

访问 http://localhost:5173, vite 会代理后端请求。

> **开发期推荐用两端口**: vite dev server 提供 HMR, 后端不挂 SPA(STATIC_DIR 不设置)。

## 生产部署 (极简单进程)

本系统支持极简部署：**仅需在服务器上运行 1 个 systemd 服务**。数据库使用 SQLite 单文件，编译后的前端静态资源直接由后端的 FastAPI 托管（通过 `STATIC_DIR` 静态目录配置），无需额外安装 Nginx 或 Caddy 服务。

> **关于前端同步**：
> 服务端部署**只需要传输编译打包好的 `frontend/dist` 目录**。前端的开发依赖（`node_modules/`）、源代码（`src/`）以及构建配置文件（`vite.config.ts`、`tsconfig.json` 等）仅在本地编译打包时需要，服务端无需保留。

### 一键部署 / 升级

在开发机上，直接执行以下 Makefile 命令（需指定远程服务器的 SSH 地址 `SERVER`）：

```bash
# 一键自动打包、精简同步、远程安装/升级
make ship SERVER=user@your-server-ip
```

该命令将自动为您完成以下 3 个步骤：
1. **本地构建前端**：在本地自动执行 `npm run build`。因配置了输出路径重定向，构建后的前端静态资源会直接生成在 `backend/dist/` 目录下。
2. **代码同步 (精简)**：使用 `rsync` 将项目同步到服务器临时目录（如 `/tmp/cronflow-src`）。**该过程通过 `deploy/rsync-exclude.list` 过滤，自动排除了整个 `frontend/` 文件夹（即所有的源码和 node_modules），仅随后端代码包一同上传已打包完成的 `backend/dist/`。**
3. **远程安装**：通过 SSH 在服务器上自动执行 `sudo bash deploy/install.sh` 进行安装或热更新。

> [!NOTE]
> `install.sh` 脚本会自动创建 `cronflow` 系统服务用户、在 `/opt/cronflow` 下配置虚拟环境、将前端静态目录绑定至后端托管，并开机自启 systemd 服务（服务在 `:8123` 端口暴露 API 与前端页面）。
>
> **升级服务**：后续修改代码后，再次在本地执行 `make ship SERVER=...` 即可（数据存放在 `/var/lib/cronflow/` 中，升级不会影响已有数据库数据）。

### 常用服务管理

```bash
# 服务状态与重启
sudo systemctl status cronflow
sudo systemctl restart cronflow

# 查看运行日志
sudo journalctl -u cronflow -f      # 实时追踪日志
sudo journalctl -u cronflow -n 200  # 查看最近 200 行日志

# 也可直接在仓库根目录下使用 Makefile 快捷命令
make status / make restart / make tail / make logs
```

### 反向代理 (可选)

如需启用 HTTPS 或配置自定义域名，可在服务前方架设一层 Nginx 或 Caddy：

```nginx
server {
    listen 443 ssl;
    server_name cronflow.internal;

    location / {
        proxy_pass http://127.0.0.1:8123;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;       # 确保 WebSocket 协议正常升级
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 86400s;
    }
}
```

## 项目结构

```
cronflow-v2/
├── Makefile                   # 开发 + 部署常用命令
├── README.md
├── deploy/
│   ├── install.sh             # 服务器一键部署脚本
│   ├── cronflow.service       # systemd unit
│   ├── cronflow.env.example   # 配置示例
│   └── rsync-exclude.list     # rsync 过滤规则列表 (排除前端源码等)
├── backend/
│   ├── pyproject.toml
│   ├── alembic/               # 迁移 (Alembic 管理 11 张表)
│   └── app/
│       ├── main.py            # ASGI 入口: sio + FastAPI + StaticFiles + SPA fallback
│       ├── core/              # config / db (aiosqlite+WAL) / eventbus /
│       │                       logging / metrics / security
│       ├── models/            # 11 张表 ORM
│       ├── schemas/           # Pydantic DTO
│       ├── routers/           # tasks/schedules/logs/cache/stats/
│       │                       notifications/win-leaders/metrics/health
│       ├── services/          # executor / scheduler / stats /
│       │                       schedule_service / task_service /
│       │                       notification_service / win_leader_service / ref_resolver
│       ├── registry/          # @register_task + introspect (Pydantic
│       │                       BaseModel JSON Schema 支持) + discover
│       ├── handlers/          # base + python_handler + curl_handler
│       └── notifiers/         # base + webhook_notifier
├── backend/tasks/             # 用户业务 python 任务
│   ├── config.py              # 路径 / 环境变量 / 超时配置 (自动加载 backend/.env)
│   ├── const.py               # 共享常量与通用标识
│   ├── util.py                # now_str / today_str / send_sms
│   ├── task_logging.py        # get_task_logger 滚动文件日志 (避免遮蔽标准库 logging)
│   ├── storage.py             # 任务数据 SQLite 访问 (dept_tree / win_leaders)
│   ├── dept.py                # 部门树抓取缓存
│   ├── overdue.py             # 每日超期检查 + 短信提醒
│   ├── data_tasks.py          # 示例任务
│   └── system_tasks.py        # 系统维护任务
├── backend/scripts/
│   └── migrate_mongo_to_sqlite.py  # 一次性旧 MongoDB 数据迁移脚本
└── frontend/
    ├── package.json
    ├── vite.config.ts
    └── src/
        ├── api/               # client + types + 各 endpoint 模块
        ├── stores/            # Pinia (stats/tasks/schedules)
        ├── composables/       # useSocket / usePagination / useTable
        ├── components/        # 6 个公共组件
        └── views/             # 8 个 View
```

部署到服务器后:

```
/opt/cronflow/
└── backend/                   # 后端源码 + .venv + 前端打包产物 (backend/dist/)

/var/lib/cronflow/cronflow.db  # SQLite 数据库
/etc/cronflow/cronflow.env     # 运行配置 (覆盖 unit Environment=)
/etc/systemd/system/cronflow.service
```

## 数据库表

| 表 | 用途 |
|---|---|
| `tasks` | curl 等表单创建任务定义 (python 任务不入库, 仅内存注册表) |
| `job_schedules` | 调度配置 + `next_run_time` (调度真相源) |
| `task_logs` | 执行日志, 重试时新建一行 (含 `attempt` 列) |
| `crawled_data_cache` | curl handler 写入的 JSON 文档 |
| `idempotency_keys` | 幂等去重表 (INSERT ON CONFLICT, 跨方言) |
| `notification_configs` | 通知渠道配置 (channel + config + events) |
| `notification_logs` | 通知发送记录 |
| `dept_tree` | 漳州市部门树缓存 (由 `缓存全市部门表` 任务全量重建) |
| `win_leaders` | 窗口负责人电话 (前端「窗口负责人」页面维护) |

## 开发任务

在 `backend/tasks/` 下新建 `.py`, 用 `@register_task` 装饰函数即自动注册为可视化任务:

```python
from app.registry import register_task

@register_task(name="我的任务", description="...")
def my_task(path: str, count: int = 10) -> dict:
    """参数会被自动自省, 前端据此渲染表单。

    :param path: 处理路径
    :param count: 处理数量
    """
    return {"path": path, "count": count}
```

支持 `async def`, executor 自动识别。同步函数会用 `asyncio.to_thread` 包装防止阻塞 event loop。

### 任务层约定

- **任务 ID 稳定**: task_id 规则为 `tasks.<模块名>.<函数名>`, 已配置调度的任务不要改模块名或函数名。
- **日志**: 业务任务需要落盘日志时统一用 `tasks.task_logging.get_task_logger(__name__)`, 会按模块名写入滚动日志 (5MB × 5 份) 到 `LOG_PATH`, 可在前端「执行日志 → 文件日志」查看; 不要把 `RotatingFileHandler` 初始化逻辑复制到各任务模块 (模块名也不要用 `logging.py`, 否则直接运行 `python tasks/xxx.py` 时会遮蔽标准库)。
- **公共能力**: 时间与短信用 `tasks.util` (`now_str` / `today_str` / `send_sms`); 常量放 `tasks.const`; 环境变量、超时与日志路径统一走 `tasks.config`; 任务业务数据统一走 `tasks.storage` (复用主库 `cronflow.db`, 不再依赖 MongoDB)。
- **窗口负责人**: `win_leaders` 表由前端「窗口负责人」页面维护, 超期任务按部门名称查询; 手机号可留空, 为空时会通知业务一科人工处理。
- **外部请求**: 统一传 `timeout=...` (默认从 `tasks.config.REQUEST_TIMEOUT` 读取), 并调用 `raise_for_status()`。
- **overdue 类任务**: 复用 `_check_guard` (异常时发送检测失败短信)、`_fetch_and_filter` (当天到期筛选)、`_split_sz_xq` / `_split_by_dept_tree` (市直/县区拆分) 与 `distribu_sms` (短信分发), 新增同类任务只写参数与拆分字段。

### 任务层环境变量

本地开发写在 `backend/.env` (由 `tasks/config.py` 自动加载), 生产写在 `/etc/cronflow/cronflow.env` (systemd 注入的环境变量优先):

| 变量 | 默认 | 说明 |
|---|---|---|
| `TASK_LOG_DIR` | `backend/log` (部署回退 `/var/lib/cronflow/log`) | 任务文件日志目录 |
| `OVERDUE_REQUEST_TIMEOUT` | 15 | 业务接口请求超时(秒) |
| `SMS_REQUEST_TIMEOUT` | 15 | 短信网关请求超时(秒) |
| `YK_SMS_RECEIVER` | 空 | 业务一科短信接收手机号 (汇总/失败/窗口电话缺失提醒) |
| `EK_SMS_RECEIVER` | 空 | 业务二科短信接收手机号 (县区汇总/失败提醒) |

### 从旧版 MongoDB 迁移数据

业务数据已改为 SQLite (`dept_tree` / `win_leaders`)。从旧版升级时执行一次迁移脚本 (可重复执行):

```bash
# 1. 建表 (部署时 install.sh 也会自动执行)
cd backend && alembic upgrade head

# 2. 从 Mongo 导入 (旧环境保留 pymongo 可直接运行; 新环境需装迁移 extra)
cd backend && .venv/bin/python scripts/migrate_mongo_to_sqlite.py
# 若新环境缺少 pymongo: pip install -e ".[migrate]" 或 uv sync --extra migrate
```

迁移脚本读取 `MONGO_HOST` / `MONGO_PORT` / `MONGO_INITDB_DATABASE` / `MONGO_INITDB_ROOT_USERNAME` / `MONGO_INITDB_ROOT_PASSWORD` (来自 `backend/.env` 或 shell 环境变量)。迁移完成后运行环境不再需要 MongoDB。

生产环境手工执行时需显式指定数据库地址 (systemd unit 中的 `DATABASE_URL` 不会自动进入 shell 环境):

```bash
sudo -u cronflow env DATABASE_URL=sqlite+aiosqlite:////var/lib/cronflow/cronflow.db \
  /opt/cronflow/backend/.venv/bin/python /opt/cronflow/backend/scripts/migrate_mongo_to_sqlite.py
```

## 新增通知渠道

实现 `Notifier` 协议 + 在 `app/notifiers/__init__.py` 注册:

```python
# app/notifiers/sms_notifier.py
class SmsNotifier:
    name = "sms"
    async def notify(self, event, config, context):
        await send_sms(config["api_key"], config["template"], context["log"])

# app/notifiers/__init__.py
from app.notifiers.sms_notifier import SmsNotifier
NOTIFIERS["sms"] = SmsNotifier()
```

前端 NotificationsView 自动支持 (channel 下拉里加一项即可)。

## 默认系统调度

启动时若不存在则自动创建:

- `[系统] 每日清理过期日志` — 每日 03:00, 保留 90 天
- `[系统] 每日清理过期缓存` — 每日 03:30, 保留 30 天

用户可在「定时调度」页禁用或修改, 删除后不会被自动复活。

## 配置项 (环境变量)

可写在 `/etc/cronflow/cronflow.env`, systemd 会自动加载:

| 变量 | 默认 | 说明 |
|---|---|---|
| `DATABASE_URL` | `sqlite+aiosqlite:////var/lib/cronflow/cronflow.db` | SQLite 文件位置 |
| `STATIC_DIR` | `/opt/cronflow/frontend` | 前端 dist 目录, 留空则不托管 SPA |
| `MAX_CONCURRENCY` | 8 | executor 协程池并发上限 |
| `TASK_RETRY_MAX` | 3 | 瞬态故障最大重试次数 |
| `TASK_RETRY_BACKOFF` | 2.0 | 退避基数, 实际等待 = base * 2^(attempt-1) |
| `TASK_DEFAULT_TIMEOUT` | 300 | handler 默认超时(秒), 5 分钟 |
| `LOG_RETENTION_DAYS` | 90 | task_logs 保留天数 |
| `CACHE_RETENTION_DAYS` | 30 | crawled_data_cache 保留天数 |
| `SCHEDULER_TICK_SECONDS` | 5 | 调度循环扫描间隔 |
| `AUTH_ENABLED` | false | 首版预留, 接 JWT 后改 true |

## 备份

```bash
sudo systemctl stop cronflow
sudo cp /var/lib/cronflow/cronflow.db ~/backup-$(date +%F).db
sudo systemctl start cronflow
```

SQLite WAL 模式下也可热备 (用 `sqlite3 .backup`):

```bash
sudo -u cronflow sqlite3 /var/lib/cronflow/cronflow.db \
    ".backup /tmp/cronflow-$(date +%F).db"
```

## 范围边界 (按需扩展)

- JWT 登录 + RBAC (路由已 `Depends(get_current_user)`, 首版放行)
- task_logs 按月分区 (3 人量级用不上)
- 任务依赖 DAG
- 短信 / 邮件 / 钉钉 / 企微 通知 (骨架已就绪, 实现一行注册即可)
