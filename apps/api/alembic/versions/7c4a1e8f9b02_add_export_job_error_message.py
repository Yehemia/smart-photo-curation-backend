"""add_export_job_error_message

Revision ID: 7c4a1e8f9b02
Revises: 29ff1382bc3d
Create Date: 2026-11-29 15:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "7c4a1e8f9b02"
down_revision: Union[str, Sequence[str], None] = "29ff1382bc3d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("export_jobs", sa.Column("error_message", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("export_jobs", "error_message")
