"""indexes on the columns the app looks rows up by (foreign keys and a date), so a lookup no longer reads the whole table

Revision ID: p3c4d5e6f7a8
Revises: f2a6c9d3b7e1
"""
from typing import Sequence, Union

from alembic import op

revision: str = "p3c4d5e6f7a8"
down_revision: Union[str, Sequence[str], None] = "f2a6c9d3b7e1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index("ix_tasks_category_id", "tasks", ["category_id"])
    op.create_index("ix_tasks_series_id", "tasks", ["series_id"])
    op.create_index("ix_tasks_scheduled_date", "tasks", ["scheduled_date"])


def downgrade() -> None:
    op.drop_index("ix_tasks_scheduled_date", table_name="tasks")
    op.drop_index("ix_tasks_series_id", table_name="tasks")
    op.drop_index("ix_tasks_category_id", table_name="tasks")
