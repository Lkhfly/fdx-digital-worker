"""Add reviewable product master imports and scoped subsidiary item mappings."""
from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "fpt_master_drafts",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("workspace", sa.String(), sa.ForeignKey("workspaces.id"), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("digest", sa.String(), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("locator", sa.String(), nullable=False),
        sa.Column("created_by", sa.String(), sa.ForeignKey("actors.id"), nullable=False),
        sa.Column("state", sa.String(), nullable=False),
        sa.Column("decided_by", sa.String(), sa.ForeignKey("actors.id")),
        sa.Column("decided_at", sa.String()),
        sa.Column("product_id", sa.String(), sa.ForeignKey("fpt_products.id")),
        sa.UniqueConstraint("workspace", "digest"),
    )
    op.create_table(
        "fpt_item_mappings",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("workspace", sa.String(), sa.ForeignKey("workspaces.id"), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("business_unit", sa.String(), nullable=False),
        sa.Column("code_key", sa.String(), nullable=False),
        sa.Column("local_code", sa.String(), nullable=False),
        sa.Column("product_id", sa.String(), sa.ForeignKey("fpt_products.id"), nullable=False),
        sa.Column("source_id", sa.String(), sa.ForeignKey("fpt_sources.id"), nullable=False),
        sa.Column("approved_by", sa.String(), sa.ForeignKey("actors.id"), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.UniqueConstraint("workspace", "business_unit", "code_key"),
    )


def downgrade():
    op.drop_table("fpt_item_mappings")
    op.drop_table("fpt_master_drafts")
