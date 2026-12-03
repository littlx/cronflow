"""执行日志路由。

GET /api/logs 支持:
- 过滤: task_ref / status / started_after / started_before
- 翻页: limit (1~500) + offset (≥0)
返回 {items, total, limit, offset} 便于前端做分页 UI。
"""
from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import delete, desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.deps import CurrentUser, get_current_user
from app.models.task_log import TaskLog

router = APIRouter(prefix="/api/logs", tags=["logs"])


def _parse_iso(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        s = s.replace("Z", "+00:00")
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"非法时间: {s} ({e})")


@router.get("")
async def get_logs(
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    task_ref: str | None = Query(None, description="按任务 ref 过滤"),
    status: str | None = Query(None, description="running | success | failed"),
    started_after: str | None = Query(None, description="ISO 时间, 含此刻之后"),
    started_before: str | None = Query(None, description="ISO 时间, 不含此刻"),
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
):
    """查询执行日志, 支持过滤 + 分页 + 时间范围。"""
    base = select(TaskLog)
    count_base = select(func.count(TaskLog.id))

    after_dt = _parse_iso(started_after)
    before_dt = _parse_iso(started_before)

    def _where(stmt):
        if task_ref:
            stmt = stmt.where(TaskLog.task_ref == task_ref)
        if status:
            stmt = stmt.where(TaskLog.status == status)
        if after_dt is not None:
            stmt = stmt.where(TaskLog.started_at >= after_dt)
        if before_dt is not None:
            stmt = stmt.where(TaskLog.started_at < before_dt)
        return stmt

    total = (await db.execute(_where(count_base))).scalar() or 0

    rows = (
        await db.execute(
            _where(base).order_by(desc(TaskLog.started_at)).offset(offset).limit(limit)
        )
    ).scalars().all()

    return {
        "items": [r.to_dict() for r in rows],
        "total": int(total),
        "limit": limit,
        "offset": offset,
    }


@router.post("/clear")
async def clear_logs(
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
):
    """清空所有日志。"""
    await db.execute(delete(TaskLog))
    await db.commit()
    # 主动广播一次空 stats, 让前端立刻刷新
    try:
        from app.core.eventbus import EVENT_STATS_UPDATE, emit
        from app.services.stats import compute_stats
        await emit(EVENT_STATS_UPDATE, await compute_stats(db))
    except Exception:
        pass
    return {"ok": True}


def _get_log_dir() -> Path:
    from tasks.config import LOG_PATH
    return LOG_PATH.resolve()


@router.get("/files")
async def list_log_files(
    user: CurrentUser = Depends(get_current_user),
):
    """列出任务日志目录下的 .log 文件。"""
    log_dir = _get_log_dir()
    if not log_dir.is_dir():
        return {"items": []}

    items = []
    for p in log_dir.iterdir():
        if p.is_file() and p.suffix == ".log":
            st = p.stat()
            items.append({
                "name": p.name,
                "size": st.st_size,
                "updated_at": datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).isoformat(),
            })
    items.sort(key=lambda x: x["updated_at"], reverse=True)
    return {"items": items}


@router.get("/files/{filename}")
async def read_log_file(
    filename: str,
    lines: int = Query(200, ge=1, le=2000),
    user: CurrentUser = Depends(get_current_user),
):
    """读取指定 .log 文件的末尾 N 行。"""
    if Path(filename).name != filename or not filename.endswith(".log"):
        raise HTTPException(status_code=400, detail="非法日志文件名")

    log_dir = _get_log_dir()
    target = (log_dir / filename).resolve()
    if target.parent != log_dir or not target.is_file():
        raise HTTPException(status_code=404, detail="日志文件不存在")

    total_lines = 0
    tail: deque[str] = deque(maxlen=lines)
    with target.open("r", encoding="utf-8", errors="replace") as f:
        for line in f:
            total_lines += 1
            tail.append(line)

    return {
        "filename": filename,
        "lines": lines,
        "total_lines": total_lines,
        "content": "".join(tail),
    }
