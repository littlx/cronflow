"""窗口负责人电话 Pydantic schema。"""
from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


def _strip(value: str | None) -> str:
    return (value or "").strip()


class WinLeaderBase(BaseModel):
    dept: str = Field(min_length=1, max_length=255, description="部门名称")
    win_leader: str = Field(default="", max_length=255, description="窗口负责人")
    telphone: str = Field(default="", max_length=50, description="负责人手机号，可留空")

    @field_validator("dept", "win_leader", "telphone", mode="before")
    @classmethod
    def _clean(cls, value):
        return _strip(value) if isinstance(value, str) else value


class WinLeaderCreate(WinLeaderBase):
    pass


class WinLeaderUpdate(BaseModel):
    dept: str | None = Field(default=None, min_length=1, max_length=255)
    win_leader: str | None = Field(default=None, max_length=255)
    telphone: str | None = Field(default=None, max_length=50)

    @field_validator("dept", "win_leader", "telphone", mode="before")
    @classmethod
    def _clean(cls, value):
        return _strip(value) if isinstance(value, str) else value


class WinLeaderOut(WinLeaderBase):
    id: int
    created_at: str | None = None
    updated_at: str | None = None
