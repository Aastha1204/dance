"""Voice shortcut token on profiles and a second (1 hour) event reminder

Revision ID: 0003
Revises: 0002
"""
import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("profiles", sa.Column("voice_token_hash", sa.String(64), nullable=True))
    op.create_index("ix_profiles_voice_token_hash", "profiles", ["voice_token_hash"])
    op.add_column("events", sa.Column("reminder_hour_sent_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("events", "reminder_hour_sent_at")
    op.drop_index("ix_profiles_voice_token_hash", table_name="profiles")
    op.drop_column("profiles", "voice_token_hash")
