"""窗口负责人电话 CRUD + 查询。"""
from __future__ import annotations

from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.win_leader import WinLeader
from app.schemas.win_leader import WinLeaderCreate, WinLeaderUpdate


class DuplicateDeptError(Exception):
    """部门名称已存在。"""


async def list_win_leaders(
    db: AsyncSession,
    search: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> dict[str, Any]:
    base = select(WinLeader)
    count_base = select(func.count(WinLeader.id))

    if search:
        keyword = f"%{search.strip()}%"
        condition = or_(
            WinLeader.dept.ilike(keyword),
            WinLeader.win_leader.ilike(keyword),
            WinLeader.telphone.ilike(keyword),
        )
        base = base.where(condition)
        count_base = count_base.where(condition)

    total = (await db.execute(count_base)).scalar() or 0
    rows = (
        await db.execute(
            base.order_by(WinLeader.dept).offset(offset).limit(limit)
        )
    ).scalars().all()
    return {
        "items": [r.to_dict() for r in rows],
        "total": int(total),
        "limit": limit,
        "offset": offset,
    }


async def _dept_exists(db: AsyncSession, dept: str, exclude_id: int | None = None) -> bool:
    stmt = select(WinLeader.id).where(WinLeader.dept == dept)
    if exclude_id is not None:
        stmt = stmt.where(WinLeader.id != exclude_id)
    return (await db.execute(stmt)).scalar_one_or_none() is not None


async def create_win_leader(db: AsyncSession, payload: WinLeaderCreate) -> WinLeader:
    if await _dept_exists(db, payload.dept):
        raise DuplicateDeptError(payload.dept)
    row = WinLeader(
        dept=payload.dept,
        win_leader=payload.win_leader,
        telphone=payload.telphone,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


async def update_win_leader(
    db: AsyncSession, leader_id: int, payload: WinLeaderUpdate
) -> WinLeader | None:
    row = await db.get(WinLeader, leader_id)
    if not row:
        return None
    data = {
        k: v for k, v in payload.model_dump(exclude_unset=True).items() if v is not None
    }
    if "dept" in data and data["dept"] != row.dept:
        if await _dept_exists(db, data["dept"], exclude_id=leader_id):
            raise DuplicateDeptError(data["dept"])
    for field in ("dept", "win_leader", "telphone"):
        if field in data:
            setattr(row, field, data[field])
    await db.commit()
    await db.refresh(row)
    return row


async def delete_win_leader(db: AsyncSession, leader_id: int) -> bool:
    row = await db.get(WinLeader, leader_id)
    if not row:
        return False
    await db.delete(row)
    await db.commit()
    return True
