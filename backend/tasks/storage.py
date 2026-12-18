"""任务层 SQLite 存储 — 替代原 MongoDB 访问。

复用主库 cronflow.db（DATABASE_URL），使用同步 sqlite3 连接在
asyncio.to_thread 中执行；WAL + busy_timeout 与 FastAPI 异步连接共存。
表结构由 Alembic 迁移创建（dept_tree / win_leaders）。
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from typing import Any, Iterator

from sqlalchemy.engine import make_url

from tasks import config as _task_config  # noqa: F401  确保先加载 backend/.env
from app.core.config import settings


def _db_path() -> str:
    url = make_url(settings.database_url)
    if url.get_backend_name() != "sqlite" or not url.database:
        raise RuntimeError(f"tasks.storage 仅支持 SQLite 文件库: {settings.database_url}")
    return url.database


@contextmanager
def _connect() -> Iterator[sqlite3.Connection]:
    path = _db_path()
    conn = sqlite3.connect(path, timeout=5.0)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA busy_timeout=5000")
        if path != ":memory:":
            conn.execute("PRAGMA journal_mode=WAL")
        yield conn
    finally:
        conn.close()


def replace_dept_tree(records: list[dict[str, Any]]) -> int:
    """全量重建部门树缓存表，返回写入条数。"""
    rows = [
        (
            r["dept_unid"],
            r.get("city", "") or "",
            r.get("county", "") or "",
            r.get("town", "") or "",
            r.get("village", "") or "",
            r["dept_name"],
        )
        for r in records
    ]
    with _connect() as conn:
        with conn:
            conn.execute("DELETE FROM dept_tree")
            conn.executemany(
                """
                INSERT INTO dept_tree (dept_unid, city, county, town, village, dept_name)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
    return len(rows)


def get_dept_counties(dept_unids: list[str]) -> dict[str, str]:
    """查询部门 -> 县区映射；市直部门对应空字符串。"""
    if not dept_unids:
        return {}
    placeholders = ",".join("?" for _ in dept_unids)
    with _connect() as conn:
        cur = conn.execute(
            f"SELECT dept_unid, county FROM dept_tree WHERE dept_unid IN ({placeholders})",
            dept_unids,
        )
        return {row["dept_unid"]: row["county"] or "" for row in cur.fetchall()}


def get_win_leader_tel(dept: str) -> str | None:
    """按部门名称查询窗口负责人手机号。"""
    with _connect() as conn:
        row = conn.execute(
            "SELECT telphone FROM win_leaders WHERE dept = ?", (dept,)
        ).fetchone()
        return row["telphone"] if row else None


def upsert_win_leaders(records: list[dict[str, Any]]) -> int:
    """按部门名称批量插入/更新窗口负责人（主要供 Mongo 数据迁移使用）。"""
    rows = [
        (
            str(r.get("dept") or "").strip(),
            str(r.get("win_leader") or "").strip(),
            str(r.get("telphone") or "").strip(),
        )
        for r in records
        if str(r.get("dept") or "").strip()
    ]
    with _connect() as conn:
        with conn:
            conn.executemany(
                """
                INSERT INTO win_leaders (dept, win_leader, telphone)
                VALUES (?, ?, ?)
                ON CONFLICT(dept) DO UPDATE SET
                    win_leader = excluded.win_leader,
                    telphone = excluded.telphone,
                    updated_at = CURRENT_TIMESTAMP
                """,
                rows,
            )
    return len(rows)
