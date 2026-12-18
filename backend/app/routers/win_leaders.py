"""窗口负责人电话 CRUD 路由。

- GET    /api/win-leaders?search=&limit=&offset=  分页查询
- POST   /api/win-leaders                          新建
- PUT    /api/win-leaders/{id}                     修改
- DELETE /api/win-leaders/{id}                     删除
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.deps import CurrentUser, get_current_user
from app.schemas.win_leader import WinLeaderCreate, WinLeaderOut, WinLeaderUpdate
from app.services import win_leader_service

router = APIRouter(prefix="/api/win-leaders", tags=["win-leaders"])


@router.get("")
async def list_win_leaders(
    search: str | None = Query(None, description="按部门/负责人/手机号模糊搜索"),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
):
    return await win_leader_service.list_win_leaders(db, search, limit, offset)


@router.post("", response_model=WinLeaderOut)
async def create_win_leader(
    payload: WinLeaderCreate,
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
):
    try:
        row = await win_leader_service.create_win_leader(db, payload)
    except win_leader_service.DuplicateDeptError as exc:
        raise HTTPException(status_code=409, detail=f"部门已存在: {exc}")
    return row.to_dict()


@router.put("/{leader_id}", response_model=WinLeaderOut)
async def update_win_leader(
    leader_id: int,
    payload: WinLeaderUpdate,
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
):
    try:
        row = await win_leader_service.update_win_leader(db, leader_id, payload)
    except win_leader_service.DuplicateDeptError as exc:
        raise HTTPException(status_code=409, detail=f"部门已存在: {exc}")
    if not row:
        raise HTTPException(status_code=404, detail="窗口负责人不存在")
    return row.to_dict()


@router.delete("/{leader_id}")
async def delete_win_leader(
    leader_id: int,
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
):
    ok = await win_leader_service.delete_win_leader(db, leader_id)
    if not ok:
        raise HTTPException(status_code=404, detail="窗口负责人不存在")
    return {"ok": True}
