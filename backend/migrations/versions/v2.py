"""Recognize only the reviewed legacy structure. Retain legacy rows in place."""

import hashlib
import json
import re
from pathlib import Path

from alembic import op

revision = "v2"
down_revision = None
root = Path(__file__).resolve().parents[1]


def upgrade():
    cur = op.get_bind().connection.driver_connection.cursor()
    execute = cur.execute
    base = (root / "base.sql").read_text()
    tables = {
        r[0]
        for r in execute(
            "select tablename from pg_tables where schemaname=current_schema and tablename!='alembic_version'"
        )
    }
    required = set(x.lower() for x in re.findall("EXISTS (\\w+)", base))
    if not tables:
        execute(base)
    elif tables - {"stock_price_audit"} != required:
        raise RuntimeError("Unrecognized tables, review migration")
    audit = """CREATE TABLE IF NOT EXISTS Stock_Price_Audit (
    audit_id SERIAL PRIMARY KEY,
    ticker VARCHAR(20) REFERENCES Stock(ticker),
    old_price NUMERIC(10,2),
    new_price NUMERIC(10,2),
    change_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    change_percentage NUMERIC(5,2)
);"""
    execute(audit)

    # Compare types, nullability, keys and check constraints with a temporary reference.
    def signature(schema):
        cols = execute(
            """select table_name,column_name,data_type,is_nullable,character_maximum_length,numeric_precision,numeric_scale from information_schema.columns
        where table_schema=%s and table_name!='alembic_version' order by 1,2""",
            (schema,),
        ).fetchall()
        keys = execute(
            """select t.relname,pg_get_constraintdef(c.oid) from pg_constraint c join pg_class t on t.oid=c.conrelid
        join pg_namespace n on n.oid=t.relnamespace where n.nspname=%s and t.relname!='alembic_version' order by 1,2""",
            (schema,),
        ).fetchall()
        return cols, keys

    original = execute("select current_schema").fetchone()[0]
    actual = signature(original)
    execute("savepoint reference_schema")
    execute("create schema stock_reference; set local search_path to stock_reference")
    execute(base + audit)
    expected = signature("stock_reference")
    execute("rollback to reference_schema")
    if actual != expected:
        raise RuntimeError("Review legacy columns and constraints")
    triggers = {
        "trigger_after_buy": "update_balance_after_buy",
        "trigger_after_user_insert": "update_broker_user_count",
        "trigger_before_sell": "prevent_overselling",
        "trigger_after_price_change": "log_price_changes",
        "trigger_before_price_update": "update_52week_high_low",
        "trigger_after_stock_price_change": "update_market_cap",
        "trigger_after_volume_change": "update_market_cap",
    }
    for table, name, proc in execute(
        """select c.relname,t.tgname,p.proname from pg_trigger t join pg_class c on t.tgrelid=c.oid join pg_proc p on p.oid=t.tgfoid where c.relnamespace=current_schema::regnamespace and not t.tgisinternal"""
    ).fetchall():
        if table not in required or triggers.get(name) != proc:
            raise RuntimeError("Review unknown triggers")
        execute(f'drop trigger "{name}" on "{table}"')
    known = set(triggers.values()) | set(
        [
            "buy_stock",
            "sell_stock",
            "get_high_stocks",
            "get_low_stocks",
            "filter_stocks",
            "get_user_portfolio",
            "get_portfolio_summary",
            "get_moving_averages",
        ]
    )
    approved = json.loads((root / "legacy_functions.json").read_text())
    for name, sig, body in execute(
        "select proname,oid::regprocedure::text,prosrc from pg_proc where pronamespace=current_schema::regnamespace"
    ).fetchall():
        if name in known:
            normalized = " ".join(re.sub(r"--[^\n]*", "", body).split())
            if hashlib.sha256(normalized.encode()).hexdigest() != approved.get(name):
                raise RuntimeError("Review changed legacy routines")
            execute("drop function " + sig)
    if execute(
        """select 1 from stock where ticker !~ '^(NSE|BSE):[A-Z0-9&._-]+$' and ticker !~ '^[A-Z0-9&._-]+[.](NS|BO)$'"""
    ).fetchone():
        raise RuntimeError(
            "Ambiguous symbol. Review exchange mapping before migration."
        )
    execute((root / "upgrade.sql").read_text())


def downgrade():
    raise RuntimeError("Restore verified pre-upgrade backup to a separate database")
