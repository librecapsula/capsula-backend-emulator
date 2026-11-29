"""SSO-сессии /authorize и сохранённые согласия (prompt=none/login/consent)."""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: Union[str, None] = "0008"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("oauth_tokens", sa.Column("sid", sa.Text(), nullable=True))
    op.add_column("oauth_codes", sa.Column("sid", sa.Text(), nullable=True))
    op.create_index("ix_oauth_tokens_sid", "oauth_tokens", ["sid"])
    op.create_table(
        "oauth_sessions",
        sa.Column("sid", sa.Text(), primary_key=True),
        sa.Column("user_id", sa.Text(), sa.ForeignKey("users.user_id", ondelete="CASCADE"), index=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.create_table(
        "oauth_consents",
        sa.Column("user_id", sa.Text(), sa.ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True),
        sa.Column("client_id", sa.Text(), primary_key=True),
        sa.Column("scope", sa.Text(), nullable=False, server_default=""),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("oauth_consents")
    op.drop_table("oauth_sessions")
    op.drop_index("ix_oauth_tokens_sid", table_name="oauth_tokens")
    op.drop_column("oauth_tokens", "sid")
    op.drop_column("oauth_codes", "sid")
