"""add oidc oauth and mcp oauth

Revision ID: a8c1d2e3f4b5
Revises: f7a1c4e8d2b6
Create Date: 2026-11-29 00:00:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision = "a8c1d2e3f4b5"
down_revision = "f7a1c4e8d2b6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    with op.batch_alter_table("users") as batch_op:
        batch_op.alter_column("hashed_password", existing_type=sa.String(length=255), nullable=True)

    with op.batch_alter_table("server_settings") as batch_op:
        cols = {c["name"] for c in inspector.get_columns("server_settings")}
        if "auth_settings" not in cols:
            batch_op.add_column(sa.Column("auth_settings", sa.JSON(), nullable=True))

    if "external_identities" not in tables:
        op.create_table(
            "external_identities",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("user_id", sa.String(length=36), nullable=False),
            sa.Column("provider", sa.String(length=50), nullable=False),
            sa.Column("issuer", sa.String(length=512), nullable=False),
            sa.Column("subject", sa.String(length=255), nullable=False),
            sa.Column("email", sa.String(length=255), nullable=True),
            sa.Column("username_hint", sa.String(length=100), nullable=True),
            sa.Column("name", sa.String(length=255), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("issuer", "subject", name="uq_external_identities_issuer_subject"),
        )
        op.create_index(op.f("ix_external_identities_user_id"), "external_identities", ["user_id"])

    if "oauth_clients" not in tables:
        op.create_table(
            "oauth_clients",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("client_id", sa.String(length=128), nullable=False),
            sa.Column("client_secret_hash", sa.String(length=64), nullable=True),
            sa.Column("client_name", sa.String(length=200), nullable=False),
            sa.Column("redirect_uris", sa.JSON(), nullable=False),
            sa.Column("grant_types", sa.JSON(), nullable=False),
            sa.Column("response_types", sa.JSON(), nullable=False),
            sa.Column("scope", sa.String(length=500), nullable=False),
            sa.Column("token_endpoint_auth_method", sa.String(length=50), nullable=False),
            sa.Column("is_confidential", sa.Boolean(), nullable=False),
            sa.Column("is_dynamic", sa.Boolean(), nullable=False),
            sa.Column("created_by_user_id", sa.String(length=36), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            op.f("ix_oauth_clients_client_id"), "oauth_clients", ["client_id"], unique=True
        )

    if "oauth_authorization_codes" not in tables:
        op.create_table(
            "oauth_authorization_codes",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("code_hash", sa.String(length=64), nullable=False),
            sa.Column("client_id", sa.String(length=128), nullable=False),
            sa.Column("user_id", sa.String(length=36), nullable=False),
            sa.Column("redirect_uri", sa.Text(), nullable=False),
            sa.Column("scope", sa.String(length=500), nullable=False),
            sa.Column("code_challenge", sa.String(length=255), nullable=False),
            sa.Column("code_challenge_method", sa.String(length=10), nullable=False),
            sa.Column("nonce", sa.String(length=255), nullable=True),
            sa.Column("resource", sa.Text(), nullable=True),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            op.f("ix_oauth_authorization_codes_client_id"),
            "oauth_authorization_codes",
            ["client_id"],
        )
        op.create_index(
            op.f("ix_oauth_authorization_codes_code_hash"),
            "oauth_authorization_codes",
            ["code_hash"],
            unique=True,
        )
        op.create_index(
            op.f("ix_oauth_authorization_codes_user_id"), "oauth_authorization_codes", ["user_id"]
        )

    if "oauth_tokens" not in tables:
        op.create_table(
            "oauth_tokens",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("token_hash", sa.String(length=64), nullable=False),
            sa.Column("token_type", sa.String(length=20), nullable=False),
            sa.Column("client_id", sa.String(length=128), nullable=False),
            sa.Column("user_id", sa.String(length=36), nullable=False),
            sa.Column("scope", sa.String(length=500), nullable=False),
            sa.Column("resource", sa.Text(), nullable=True),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("parent_token_id", sa.String(length=36), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_oauth_tokens_client_id"), "oauth_tokens", ["client_id"])
        op.create_index(
            op.f("ix_oauth_tokens_token_hash"), "oauth_tokens", ["token_hash"], unique=True
        )
        op.create_index(op.f("ix_oauth_tokens_user_id"), "oauth_tokens", ["user_id"])

    if "oauth_signing_keys" not in tables:
        op.create_table(
            "oauth_signing_keys",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("kid", sa.String(length=64), nullable=False),
            sa.Column("private_jwk_encrypted", sa.Text(), nullable=False),
            sa.Column("public_jwk", sa.JSON(), nullable=False),
            sa.Column("is_active", sa.Boolean(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("kid", name="uq_oauth_signing_keys_kid"),
        )

    if "external_auth_states" not in tables:
        op.create_table(
            "external_auth_states",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("state_hash", sa.String(length=64), nullable=False),
            sa.Column("provider", sa.String(length=50), nullable=False),
            sa.Column("nonce", sa.String(length=255), nullable=False),
            sa.Column("code_verifier", sa.String(length=255), nullable=False),
            sa.Column("redirect_to", sa.Text(), nullable=True),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("metadata_json", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            op.f("ix_external_auth_states_state_hash"),
            "external_auth_states",
            ["state_hash"],
            unique=True,
        )


def downgrade() -> None:
    op.drop_index(op.f("ix_external_auth_states_state_hash"), table_name="external_auth_states")
    op.drop_table("external_auth_states")
    op.drop_index(op.f("ix_oauth_tokens_user_id"), table_name="oauth_tokens")
    op.drop_index(op.f("ix_oauth_tokens_token_hash"), table_name="oauth_tokens")
    op.drop_index(op.f("ix_oauth_tokens_client_id"), table_name="oauth_tokens")
    op.drop_table("oauth_tokens")
    op.drop_table("oauth_signing_keys")
    op.drop_index(
        op.f("ix_oauth_authorization_codes_user_id"), table_name="oauth_authorization_codes"
    )
    op.drop_index(
        op.f("ix_oauth_authorization_codes_code_hash"), table_name="oauth_authorization_codes"
    )
    op.drop_index(
        op.f("ix_oauth_authorization_codes_client_id"), table_name="oauth_authorization_codes"
    )
    op.drop_table("oauth_authorization_codes")
    op.drop_index(op.f("ix_oauth_clients_client_id"), table_name="oauth_clients")
    op.drop_table("oauth_clients")
    op.drop_index(op.f("ix_external_identities_user_id"), table_name="external_identities")
    op.drop_table("external_identities")
    with op.batch_alter_table("server_settings") as batch_op:
        batch_op.drop_column("auth_settings")
    with op.batch_alter_table("users") as batch_op:
        batch_op.alter_column(
            "hashed_password", existing_type=sa.String(length=255), nullable=False
        )
