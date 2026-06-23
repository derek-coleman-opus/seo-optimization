"""research snapshots, webflow pushes, and AEO/research columns on suggestions

Revision ID: 0002_research_webflow
Revises: 0001_initial
Create Date: 2026-06-22
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

import seo_core.db.models  # noqa: F401
from seo_core.db.base import Base

revision = "0002_research_webflow"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("suggestions", sa.Column("aeo", postgresql.JSONB))
    op.add_column("suggestions", sa.Column("research", postgresql.JSONB))
    # New tables are created from the ORM metadata (checkfirst skips existing ones).
    Base.metadata.create_all(op.get_bind())


def downgrade() -> None:
    op.drop_table("webflow_pushes")
    op.drop_table("research_snapshots")
    op.drop_column("suggestions", "research")
    op.drop_column("suggestions", "aeo")
