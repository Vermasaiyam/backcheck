import os
import sqlite3

DB_PATH = os.environ.get("BACKCHECK_DB", "backcheck.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY, entity TEXT NOT NULL, entity_id TEXT NOT NULL,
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
  id INTEGER PRIMARY KEY, agent TEXT NOT NULL, model TEXT NOT NULL,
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


def connect(path=None):
    conn = sqlite3.connect(path or DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    return conn
