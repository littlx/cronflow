import os
from pathlib import Path

ROOT = Path(__file__).parent.parent
_default_log = ROOT / "log"


def _resolve_log_path() -> Path:
    if env_dir := os.environ.get("TASK_LOG_DIR"):
        return Path(env_dir)
    # 本地开发时 ROOT/log 可写；systemd 部署后 /opt/cronflow/backend 属 root 只读，回退到 /var/lib/cronflow/log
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
