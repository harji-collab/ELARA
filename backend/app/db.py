"""Database access. Two kinds of transaction:

* tenant_tx(tenant_id): switches to the RLS-restricted role and pins app.tenant_id. Everything a
  tenant user or the AI agent does runs here, so Postgres itself blocks cross-tenant access even
  if application code forgets a WHERE clause.
* system_tx(): platform-level work (auth lookup, webhook routing, super-admin aggregates, cron).
"""
import json
from contextlib import contextmanager
from typing import Any, Iterator
from uuid import UUID

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from .config import get_settings

_pool: ConnectionPool | None = None


def pool() -> ConnectionPool:
    global _pool
    if _pool is None:
        s = get_settings()
        _pool = ConnectionPool(s.database_url, min_size=1, max_size=s.db_pool_size,
                               kwargs={"row_factory": dict_row, "autocommit": False}, open=True)
    return _pool


def close_pool() -> None:
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


def _adapt(v: Any) -> Any:
    if isinstance(v, (dict, list)):
        return Jsonb(v)
    return v


class Tx:
    def __init__(self, conn: Connection, tenant_id: str | None = None):
        self.conn = conn
        self.tenant_id = tenant_id

    def q(self, sql: str, params: dict | tuple | list | None = None) -> list[dict]:
        if isinstance(params, dict):
            params = {k: _adapt(v) for k, v in params.items()}
        elif params is not None:
            params = [_adapt(v) for v in params]
        cur = self.conn.execute(sql, params)
        return cur.fetchall() if cur.description else []

    def one(self, sql: str, params=None) -> dict | None:
        rows = self.q(sql, params)
        return rows[0] if rows else None

    def val(self, sql: str, params=None) -> Any:
        row = self.one(sql, params)
        return next(iter(row.values())) if row else None

    def insert(self, table: str, data: dict) -> dict:
        cols = ", ".join(data)
        ph = ", ".join(f"%({k})s" for k in data)
        return self.one(f"insert into {table} ({cols}) values ({ph}) returning *", data)  # table names are code constants

    def update(self, table: str, row_id: str, data: dict) -> dict | None:
        if not data:
            return self.one(f"select * from {table} where id = %s", [row_id])
        sets = ", ".join(f"{k} = %({k})s" for k in data)
        return self.one(f"update {table} set {sets} where id = %(_id)s returning *", {**data, "_id": row_id})


@contextmanager
def tenant_tx(tenant_id: str | UUID) -> Iterator[Tx]:
    tid = str(UUID(str(tenant_id)))  # validates format; never interpolated raw
    with pool().connection() as conn:
        with conn.transaction():
            conn.execute("set local role tnai_app")
            conn.execute("select set_config('app.tenant_id', %s, true)", [tid])
            yield Tx(conn, tid)


@contextmanager
def system_tx() -> Iterator[Tx]:
    with pool().connection() as conn:
        with conn.transaction():
            yield Tx(conn)


def jsonable(obj: Any) -> Any:
    """Make DB rows JSON-safe (UUID, datetime, Decimal)."""
    return json.loads(json.dumps(obj, default=_default))


def _default(o: Any) -> Any:
    from datetime import date, datetime
    from decimal import Decimal
    if isinstance(o, UUID):
        return str(o)
    if isinstance(o, (datetime, date)):
        return o.isoformat()
    if isinstance(o, Decimal):
        return float(o)
    raise TypeError(type(o))
