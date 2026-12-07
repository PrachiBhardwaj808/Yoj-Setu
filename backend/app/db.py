# app/db.py
#
# Production PostgreSQL connection pooling layer for Supabase using psycopg3 + psycopg_pool.
# Connects exclusively via DATABASE_URL with SSL enforcement and Supavisor compatibility.

import os
import threading
from contextlib import contextmanager
from typing import Optional
from urllib.parse import urlparse, parse_qs, urlencode, urlunparse

import psycopg
from psycopg.rows import dict_row, tuple_row
from psycopg_pool import ConnectionPool

from app.config import (
    DATABASE_URL,
    DB_POOL_MIN_SIZE,
    DB_POOL_MAX_SIZE,
    DB_CONNECT_TIMEOUT,
    DB_SSL_MODE,
)

_pool_lock = threading.Lock()
_pg_pool: Optional[ConnectionPool] = None


def build_postgres_dsn(raw_url: Optional[str] = None) -> str:
    """
    Validates and normalizes DATABASE_URL for PostgreSQL / Supabase connections.
    Ensures `postgresql://` scheme and enforces `sslmode=require` for remote hosts.
    Never logs or returns unmasked credentials.
    """
    dsn = (raw_url if raw_url is not None else os.getenv("DATABASE_URL", DATABASE_URL)).strip()
    if not dsn:
        raise RuntimeError(
            "DATABASE_URL is not configured. Copy backend/.env.example to backend/.env "
            "and set your Supabase PostgreSQL DATABASE_URL."
        )

    if dsn.startswith("postgres://"):
        dsn = "postgresql://" + dsn[len("postgres://"):]

    parsed = urlparse(dsn)
    if parsed.scheme not in ("postgresql", "postgres"):
        raise ValueError(
            f"Unsupported database scheme '{parsed.scheme}'. PostgreSQL ('postgresql://') is required."
        )

    hostname = (parsed.hostname or "").lower()
    query = parse_qs(parsed.query, keep_blank_values=True)
    if "sslmode" not in query and hostname not in ("localhost", "127.0.0.1", "::1", ""):
        query["sslmode"] = [DB_SSL_MODE or "require"]
        new_query = urlencode(query, doseq=True)
        dsn = urlunparse(parsed._replace(query=new_query))

    return dsn


def redact_dsn(raw_url: Optional[str]) -> str:
    """Returns a safe representation of a PostgreSQL DSN with the password masked."""
    if not raw_url:
        return "<not configured>"
    try:
        parsed = urlparse(raw_url)
        if parsed.password:
            netloc = parsed.netloc.replace(f":{parsed.password}@", ":****@")
            return urlunparse(parsed._replace(netloc=netloc))
        return raw_url
    except Exception:
        return "<invalid dsn>"


class PostgresConnectionWrapper:
    """
    Pool-managed PostgreSQL connection wrapper.
    Provides `cursor(dictionary=True)` compatibility and safely returns the underlying
    connection to the pool on close() or context exit.
    """

    def __init__(self, pool: ConnectionPool, raw_conn: psycopg.Connection):
        self._pool = pool
        self._conn = raw_conn
        self._closed = False

    def cursor(self, dictionary: bool = True):
        if self._closed:
            raise RuntimeError("Cannot open cursor on a closed database connection.")
        factory = dict_row if dictionary else tuple_row
        return self._conn.cursor(row_factory=factory)

    def commit(self):
        if not self._closed:
            self._conn.commit()

    def rollback(self):
        if not self._closed:
            self._conn.rollback()

    def close(self):
        if not self._closed:
            self._closed = True
            try:
                if self._conn.info.transaction_status != psycopg.pq.TransactionStatus.IDLE:
                    self._conn.rollback()
            except Exception:
                pass
            finally:
                self._pool.putconn(self._conn)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        try:
            if exc_type is not None:
                self.rollback()
        finally:
            self.close()
        return False


def init_db_engine(force: bool = False) -> str:
    """
    Initializes the PostgreSQL connection pool once using DATABASE_URL.
    Returns 'postgresql'. Raises RuntimeError if DATABASE_URL is missing or unreachable.
    """
    global _pg_pool
    with _pool_lock:
        if _pg_pool is not None and not force:
            return "postgresql"

        if _pg_pool is not None and force:
            try:
                _pg_pool.close()
            except Exception:
                pass
            _pg_pool = None

        dsn = build_postgres_dsn()
        min_size = max(1, DB_POOL_MIN_SIZE)
        max_size = max(min_size, DB_POOL_MAX_SIZE)

        try:
            # prepare_threshold=None disables server-side prepared statements for
            # compatibility with Supabase Supavisor Transaction Pooler (port 6543).
            pool = ConnectionPool(
                conninfo=dsn,
                min_size=min_size,
                max_size=max_size,
                timeout=float(DB_CONNECT_TIMEOUT),
                open=True,
                kwargs={
                    "connect_timeout": DB_CONNECT_TIMEOUT,
                    "prepare_threshold": None,
                    "options": "-c TimeZone=UTC",
                },
            )
            pool.wait(timeout=float(DB_CONNECT_TIMEOUT))

            with pool.connection() as test_conn:
                with test_conn.cursor() as cur:
                    cur.execute("SELECT 1")

            _pg_pool = pool
            return "postgresql"
        except Exception as exc:
            try:
                if "pool" in locals():
                    pool.close()
            except Exception:
                pass
            raise RuntimeError(
                f"Failed to connect to PostgreSQL ({redact_dsn(dsn)}): {exc}"
            ) from exc


def get_active_engine() -> str:
    """Returns the active database engine name ('postgresql')."""
    if _pg_pool is None:
        init_db_engine()
    return "postgresql"


def get_connection() -> PostgresConnectionWrapper:
    """
    Acquires a connection from the PostgreSQL connection pool.
    Callers MUST call conn.close() (or use `with get_connection() as conn:`) to release it.
    """
    global _pg_pool
    if _pg_pool is None:
        init_db_engine()

    if _pg_pool is None:
        raise RuntimeError("PostgreSQL connection pool is not initialized.")

    raw_conn = _pg_pool.getconn(timeout=float(DB_CONNECT_TIMEOUT))
    return PostgresConnectionWrapper(_pg_pool, raw_conn)


@contextmanager
def db_transaction():
    """
    Context manager providing an atomic PostgreSQL transaction.
    Commits on clean exit, rolls back on exception, and always returns connection to pool.
    """
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def ping_db() -> bool:
    """Verifies live PostgreSQL connectivity."""
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT 1 AS ok")
        row = cur.fetchone()
        return bool(row and row.get("ok") == 1)


def close_pool():
    """Closes the PostgreSQL connection pool on application shutdown."""
    global _pg_pool
    with _pool_lock:
        if _pg_pool is not None:
            try:
                _pg_pool.close()
            finally:
                _pg_pool = None
