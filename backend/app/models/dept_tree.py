"""漳州市部门树缓存表 — 替代原 MongoDB swb_zhangzhou_dept_tree 集合。

由 dept.cache_zhangzhou_dept_tree 任务全量重建，service_guide /
yjs_service_guide_problem 任务按 dept_unid 查询县区归属。
"""
from __future__ import annotations

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class DeptTreeEntry(Base):
    __tablename__ = "dept_tree"

    dept_unid: Mapped[str] = mapped_column(String(64), primary_key=True)
    city: Mapped[str] = mapped_column(String(255), nullable=False, default="", server_default="")
    county: Mapped[str] = mapped_column(String(255), nullable=False, default="", server_default="")
    town: Mapped[str] = mapped_column(String(255), nullable=False, default="", server_default="")
    village: Mapped[str] = mapped_column(String(255), nullable=False, default="", server_default="")
    dept_name: Mapped[str] = mapped_column(String(255), nullable=False)
