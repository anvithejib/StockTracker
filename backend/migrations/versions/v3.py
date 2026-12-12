"""Track corporate action provenance and public availability of quarterly reports."""

from alembic import op

revision = "v3"
down_revision = "v2"


def upgrade():
    op.execute("""
    alter table quarterly_financials add column released date,add column source text default 'legacy';
    alter table actions alter column split set not null,alter column dividend set not null,add check(dividend=round(dividend,2));
    create table position_actions(
        user_id int references users,ticker text,day date,
        extra_shares int not null check(extra_shares>=0),dividend numeric(20,2) not null,
        foreign key(ticker,day) references actions,
        primary key(user_id,ticker,day)
    );
    create index if not exists pending_jobs on jobs(status,lease,id);
    create index if not exists alerts_active on alerts(ticker) where active;
    """)


def downgrade():
    raise RuntimeError("Use a verified pre-upgrade backup")
