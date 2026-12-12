"""Generate a local-only data dictionary from PostgreSQL metadata, without selecting user rows."""

from pathlib import Path
from urllib.parse import urlsplit

from sqlalchemy import create_engine, inspect

from backend.app.config import settings


def generate():
    config = settings(None)
    url = config["DATABASE_URL"]
    parsed = urlsplit(url)
    if config["APP_ENV"] != "development" or (
        parsed.hostname,
        parsed.port,
        parsed.path,
    ) != ("127.0.0.1", 55439, "/stock_demo"):
        raise SystemExit("Use the native synthetic launcher")
    engine = create_engine(
        url.replace("postgresql://", "postgresql+psycopg://"), hide_parameters=True
    )
    try:
        db = inspect(engine)
        tables = sorted(set(db.get_table_names()) - {"alembic_version"})
        data = [
            "# PostgreSQL schema",
            "",
            "Generated with `python local.py scripts.schema` from the isolated schema after Alembic v4. Only metadata is read.",
            "",
            "## Foreign keys",
            "",
            "```mermaid",
            "flowchart LR",
        ]
        columns = []
        for table in tables:
            data.append(f'    {table}["{table}"]')
            for fk in db.get_foreign_keys(table):
                label = ", ".join(fk["constrained_columns"])
                data.append(f'    {table} -->|"{label}"| {fk["referred_table"]}')
            columns.extend(
                [
                    "",
                    f"### {table}",
                    "",
                    "|Column|Type|Nullable|Key|",
                    "|---|---|---|---|",
                ]
            )
            keys = db.get_pk_constraint(table)["constrained_columns"]
            for column in db.get_columns(table):
                name = column["name"]
                columns.append(
                    f"|{name}|{column['type']}|{'yes' if column['nullable'] else 'no'}|{'PK' if name in keys else ''}|"
                )
        Path("docs/schema.md").write_text(
            "\n".join(data + ["```", "", "## Columns"] + columns) + "\n",
            encoding="utf8",
        )
        print("Tables documented:", len(tables))
    finally:
        engine.dispose()


if __name__ == "__main__":
    generate()
