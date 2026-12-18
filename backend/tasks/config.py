"""任务层配置 — 路径、环境变量加载与超时参数统一入口。"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).parent.parent


def load_env() -> None:
    """加载 backend 下的 .env 文件（systemd 注入的环境变量优先）。"""
    env_file = ROOT / (".env_dev" if os.environ.get("FLASK_ENV") == "development" else ".env")
    try:
        if env_file.is_file() and os.access(env_file, os.R_OK):
            load_dotenv(env_file)
    except OSError:
        # 以其他用户执行脚本时可能无权读取该文件，忽略并依赖已有环境变量
        pass


load_env()

# 任务文件日志目录：本地开发用 backend/log；部署后源码只读，回退到 /var/lib/cronflow/log
_default_log = ROOT / "log"


def _resolve_log_path() -> Path:
    if env_dir := os.environ.get("TASK_LOG_DIR"):
        return Path(env_dir)
    if (_default_log.exists() and os.access(_default_log, os.W_OK)) or (
        not _default_log.exists() and os.access(ROOT, os.W_OK)
    ):
        return _default_log
    data_dir = Path("/var/lib/cronflow")
    if data_dir.is_dir() and os.access(data_dir, os.W_OK):
        return data_dir / "log"
    return _default_log


LOG_PATH = _resolve_log_path()
try:
    LOG_PATH.mkdir(parents=True, exist_ok=True)
except OSError:
    pass

# 外部接口超时（秒）
REQUEST_TIMEOUT = int(os.environ.get("OVERDUE_REQUEST_TIMEOUT", "15"))
SMS_TIMEOUT = int(os.environ.get("SMS_REQUEST_TIMEOUT", "15"))
