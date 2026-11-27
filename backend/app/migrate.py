"""Tiny migration runner: applies supabase/migrations/*.sql in order, once each.
Usage: python -m app.migrate   (the same files also work with `supabase db push`)."""
from pathlib import Path

import psycopg

from .config import get_settings

MIGRATIONS = Path(__file__).resolve().parents[2] / "supabase" / "migrations"


def run(database_url: str | None = None, quiet: bool = False) -> list[str]:
    applied = []
    with psycopg.connect(database_url or get_settings().database_url, autocommit=True) as conn:
        conn.execute("create table if not exists schema_migrations (name text primary key, applied_at timestamptz default now())")
        done = {r[0] for r in conn.execute("select name from schema_migrations")}
        for f in sorted(MIGRATIONS.glob("*.sql")):
            if f.name in done:
                continue
            with conn.transaction():
                conn.execute(f.read_text())
                conn.execute("insert into schema_migrations (name) values (%s)", [f.name])
            applied.append(f.name)
            if not quiet:
                print("applied", f.name)
    if not quiet and not applied:
        print("database is up to date")
    return applied


if __name__ == "__main__":
    run()
