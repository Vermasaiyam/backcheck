import os
import sqlite3

DB_PATH = os.environ.get("BACKCHECK_DB", "backcheck.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
  id {serial}, entity TEXT NOT NULL, entity_id TEXT NOT NULL,
  ts TEXT NOT NULL, kind TEXT NOT NULL, data TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS events_lookup ON events (entity, entity_id, ts);
CREATE TABLE IF NOT EXISTS policies (
  version TEXT PRIMARY KEY, effective_from TEXT NOT NULL, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cases (
  id TEXT PRIMARY KEY, opened_at TEXT NOT NULL, customer_id TEXT NOT NULL,
  order_id TEXT NOT NULL, type TEXT NOT NULL, amount_paise INTEGER NOT NULL,
  message TEXT NOT NULL, has_photo INTEGER NOT NULL,
  human_decision TEXT CHECK (human_decision IN ('approve', 'reject')));
CREATE TABLE IF NOT EXISTS runs (
  id {serial}, agent TEXT NOT NULL, model TEXT NOT NULL,
  prompt_hash TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS decisions (
  run_id INTEGER NOT NULL REFERENCES runs, case_id TEXT NOT NULL REFERENCES cases,
  repeat INTEGER NOT NULL, decision TEXT NOT NULL, reason TEXT NOT NULL,
  lookups TEXT NOT NULL, input_tokens INTEGER NOT NULL, output_tokens INTEGER NOT NULL,
  seconds REAL NOT NULL, PRIMARY KEY (run_id, case_id, repeat));
CREATE TABLE IF NOT EXISTS reviews (
  run_id INTEGER NOT NULL REFERENCES runs, case_id TEXT NOT NULL REFERENCES cases,
  right_side TEXT NOT NULL CHECK (right_side IN ('human', 'agent')),
  PRIMARY KEY (run_id, case_id));
"""


class Row:
    """A Postgres row that reads like sqlite3.Row: by position or by column name."""

    def __init__(self, names, values):
        self._names, self._values = names, values

    def __getitem__(self, key):
        return self._values[key if isinstance(key, int) else self._names.index(key)]

    def __iter__(self):
        return iter(self._values)

    def keys(self):
        return self._names


class Postgres:
    def __init__(self, url):
        import psycopg

        def rows(cursor):
            names = [c.name for c in cursor.description or []]
            return lambda values: Row(names, values)

        self._conn = psycopg.connect(url, row_factory=rows)

    def execute(self, sql, params=()):
        # The queries are written with "?"; none of them has a literal "?" or "%".
        return self._conn.execute(sql.replace("?", "%s"), params or None)

    def commit(self):
        self._conn.commit()

    def close(self):
        self._conn.close()


def connect(target=None):
    """A SQLite path, or a postgresql:// URL."""
    target = str(target or DB_PATH)
    if target.startswith(("postgres://", "postgresql://")):
        conn = Postgres(target)
        conn.execute(SCHEMA.replace("{serial}", "BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY"))
        conn.commit()
        return conn
    conn = sqlite3.connect(target, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA.replace("{serial}", "INTEGER PRIMARY KEY"))
    return conn
