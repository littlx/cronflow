"""窗口负责人电话表 — 替代原 MongoDB win_leader 集合。

供 overdue 短信任务按部门查询负责人手机号，同时通过前端页面维护。
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class WinLeader(Base):
    __tablename__ = "win_leaders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    dept: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    win_leader: Mapped[str] = mapped_column(
        String(255), nullable=False, default="", server_default=""
    )
    telphone: Mapped[str] = mapped_column(
        String(50), nullable=False, default="", server_default=""
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=_utcnow, onupdate=_utcnow, nullable=False
    )

    @staticmethod
    def _iso(dt: datetime | None) -> str | None:
        if not dt:
            return None
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.isoformat()

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "dept": self.dept,
            "win_leader": self.win_leader or "",
            "telphone": self.telphone or "",
            "created_at": self._iso(self.created_at),
            "updated_at": self._iso(self.updated_at),
        }
