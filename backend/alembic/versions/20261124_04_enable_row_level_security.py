"""Enable row-level security for application-managed PostgreSQL tables.

Revision ID: 20261124_04
Revises: 20261123_03
Create Date: 2026-11-24
"""

from typing import Sequence, Union

from alembic import op


revision: str = "20261124_04"
down_revision: Union[str, None] = "20261123_03"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

RLS_TABLES = ("components", "alembic_version")


def _is_postgresql() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def upgrade() -> None:
    """Prevent Supabase's auto-exposed API from accessing app tables directly."""
    if not _is_postgresql():
        return
    for table_name in RLS_TABLES:
        op.execute(f'ALTER TABLE "{table_name}" ENABLE ROW LEVEL SECURITY')


def downgrade() -> None:
    """Disable RLS only when explicitly downgrading this migration."""
    if not _is_postgresql():
        return
    for table_name in RLS_TABLES:
        op.execute(f'ALTER TABLE "{table_name}" DISABLE ROW LEVEL SECURITY')
