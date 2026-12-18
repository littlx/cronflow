"""add task data tables — dept_tree / win_leaders 替代 MongoDB 集合

Revision ID: 0003
Revises: 5a958714454d
Create Date: 2026-12-18
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: Union[str, None] = "5a958714454d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "dept_tree",
        sa.Column("dept_unid", sa.String(64), primary_key=True),
        sa.Column("city", sa.String(255), nullable=False, server_default=""),
        sa.Column("county", sa.String(255), nullable=False, server_default=""),
        sa.Column("town", sa.String(255), nullable=False, server_default=""),
        sa.Column("village", sa.String(255), nullable=False, server_default=""),
        sa.Column("dept_name", sa.String(255), nullable=False),
    )

    op.create_table(
        "win_leaders",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("dept", sa.String(255), nullable=False),
        sa.Column("win_leader", sa.String(255), nullable=False, server_default=""),
        sa.Column("telphone", sa.String(50), nullable=False, server_default=""),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index("ix_win_leaders_dept", "win_leaders", ["dept"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_win_leaders_dept", table_name="win_leaders")
    op.drop_table("win_leaders")
    op.drop_table("dept_tree")
