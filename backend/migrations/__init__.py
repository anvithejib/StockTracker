from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine


def migrate(url, schema="public", rehearsal=False):
    engine = create_engine(
        url.replace("postgresql://", "postgresql+psycopg://"),
        echo=False,
        hide_parameters=True,
    )
    cfg = Config()
    cfg.set_main_option("script_location", str(Path(__file__).parent))
    try:
        with engine.begin() as db:
            db.exec_driver_sql(
                "SET LOCAL search_path TO "
                + engine.dialect.identifier_preparer.quote(schema)
            )
            db.exec_driver_sql("SET LOCAL timezone='UTC'")
            cfg.attributes["connection"] = db
            command.upgrade(cfg, "head")
            if rehearsal:
                db.rollback()
    finally:
        engine.dispose()
