"""Non-destructive migration script: SQLite (app.db) -> Supabase PostgreSQL.

Usage:
    python scripts/migrate_sqlite_to_supabase.py --sqlite-path ./data/app.db --postgres-url "$DATABASE_URL"
"""

import argparse
import os
import sys
from pathlib import Path

from sqlalchemy import create_engine, inspect, text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.core.config import settings
from app.models.models import Base


def migrate(sqlite_path: Path, postgres_url: str) -> int:
    if not sqlite_path.exists():
        print(f"[ERROR] SQLite database not found: {sqlite_path}")
        return 1

    if postgres_url.startswith("postgres://"):
        postgres_url = "postgresql://" + postgres_url[len("postgres://"):]

    src_engine = create_engine(f"sqlite:///{sqlite_path.resolve()}")
    dst_engine = create_engine(
        postgres_url,
        pool_pre_ping=True,
        connect_args={"sslmode": "require"} if "sslmode=" not in postgres_url else {},
    )

    Base.metadata.create_all(bind=dst_engine)

    table_order = [t.name for t in Base.metadata.sorted_tables]
    src_tables = set(inspect(src_engine).get_table_names())

    total_migrated = 0
    for table_name in table_order:
        if table_name not in src_tables:
            continue
        table = Base.metadata.tables[table_name]
        with src_engine.connect() as src_conn:
            rows = src_conn.execute(table.select()).mappings().all()

        if not rows:
            print(f"[OK] {table_name}: 0 rows (empty)")
            continue

        inserted = 0
        with dst_engine.begin() as dst_conn:
            existing_ids = set()
            if "id" in table.c:
                existing_ids = {
                    r[0] for r in dst_conn.execute(text(f'SELECT id FROM "{table_name}"')).fetchall()
                }
            for row in rows:
                data = dict(row)
                if "id" in data and data["id"] in existing_ids:
                    continue
                dst_conn.execute(table.insert().values(**data))
                inserted += 1

            if "id" in table.c:
                dst_conn.execute(
                    text(
                        f"SELECT setval(pg_get_serial_sequence('\"{table_name}\"', 'id'), "
                        f"COALESCE((SELECT MAX(id) FROM \"{table_name}\"), 1), true);"
                    )
                )

        with dst_engine.connect() as dst_conn:
            dst_count = dst_conn.execute(text(f'SELECT COUNT(*) FROM "{table_name}"')).scalar()

        if dst_count < len(rows):
            raise RuntimeError(
                f"Verification failed for {table_name}: source={len(rows)}, dest_total={dst_count}"
            )

        print(f"[OK] {table_name}: source={len(rows)}, newly_inserted={inserted}, dest_total={dst_count}")
        total_migrated += inserted

    print(f"[DONE] Migration complete. Total newly inserted rows: {total_migrated}")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Migrate SQLite data to Supabase PostgreSQL.")
    parser.add_argument("--sqlite-path", default="./data/app.db", help="Path to source SQLite app.db")
    parser.add_argument(
        "--postgres-url",
        default=os.environ.get("DATABASE_URL") or settings.DATABASE_URL,
        help="Target Supabase PostgreSQL DATABASE_URL",
    )
    args = parser.parse_args()
    if not args.postgres_url or not args.postgres_url.startswith(("postgres://", "postgresql://")):
        print("[ERROR] Provide a valid PostgreSQL --postgres-url or set DATABASE_URL.")
        sys.exit(1)
    sys.exit(migrate(Path(args.sqlite_path), args.postgres_url))
