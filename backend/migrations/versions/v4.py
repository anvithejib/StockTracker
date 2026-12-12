"""Immutable, model-versioned scores for completed synthetic sessions."""

from alembic import op

revision = "v4"
down_revision = "v3"


def upgrade():
    op.execute("""
        create table model_scores (
            ticker text references stock,
            day date references sessions,
            version text,
            prediction jsonb not null,
            created timestamptz not null default now(),
            primary key(ticker, day, version)
        )
    """)


def downgrade():
    raise RuntimeError("Restore the pre-upgrade backup")
