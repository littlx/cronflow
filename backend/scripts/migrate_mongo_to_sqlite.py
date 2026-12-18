"""一次性数据迁移：MongoDB -> SQLite (dept_tree / win_leaders)。

前置条件:
1. 已执行 `alembic upgrade head` 创建 SQLite 表；
2. 当前 Python 环境可 import pymongo（`pip install -e ".[migrate]"` 或保留旧环境）。

用法（在 backend 目录下）:
    python scripts/migrate_mongo_to_sqlite.py

可重复执行：部门树全量替换，窗口负责人按部门 upsert。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

# 允许直接以 `python scripts/migrate_mongo_to_sqlite.py` 运行
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tasks import config as _task_config  # noqa: F401,E402  加载 backend/.env
from tasks.storage import replace_dept_tree, upsert_win_leaders  # noqa: E402


def main() -> None:
    try:
        from pymongo import MongoClient
    except ImportError as exc:
        raise SystemExit(
            "缺少 pymongo，请先安装迁移依赖：pip install -e '.[migrate]' 或 uv sync --extra migrate"
        ) from exc

    timeout_ms = int(os.environ.get("MONGO_TIMEOUT_MS", "5000"))
    client = MongoClient(
        host=os.environ.get("MONGO_HOST", "localhost"),
        port=int(os.environ.get("MONGO_PORT", "27017")),
        username=os.environ.get("MONGO_INITDB_ROOT_USERNAME"),
        password=os.environ.get("MONGO_INITDB_ROOT_PASSWORD"),
        authSource="admin",
        serverSelectionTimeoutMS=timeout_ms,
        connectTimeoutMS=timeout_ms,
        socketTimeoutMS=timeout_ms,
    )
    db = client[os.environ.get("MONGO_INITDB_DATABASE", "test")]

    try:
        dept_docs = list(db["swb_zhangzhou_dept_tree"].find({}))
        dept_records = [
            {
                "dept_unid": str(d["deptUnid"]),
                "city": d.get("市", "") or "",
                "county": d.get("县", "") or "",
                "town": d.get("镇", "") or "",
                "village": d.get("村", "") or "",
                "dept_name": d.get("部门名称", "") or "",
            }
            for d in dept_docs
            if d.get("deptUnid")
        ]
        dept_count = replace_dept_tree(dept_records)
        print(f"dept_tree 迁移完成: {dept_count}/{len(dept_docs)} 条")

        leader_docs = list(db["win_leader"].find({}))
        leader_records = [
            {
                "dept": d.get("dept", ""),
                "win_leader": d.get("win_leader", ""),
                "telphone": d.get("telphone", ""),
            }
            for d in leader_docs
        ]
        leader_count = upsert_win_leaders(leader_records)
        print(f"win_leaders 迁移完成: {leader_count}/{len(leader_docs)} 条")
    except Exception as exc:
        if "no such table" in str(exc).lower():
            raise SystemExit("SQLite 表不存在，请先在 backend 目录执行: alembic upgrade head") from exc
        raise
    finally:
        client.close()


if __name__ == "__main__":
    main()
