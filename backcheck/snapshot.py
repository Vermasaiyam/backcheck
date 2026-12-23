"""The only way an agent reads the business: everything as it was when the case opened."""
import json
from datetime import date


class Snapshot:
    def __init__(self, conn, case_id):
        row = conn.execute("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone()
        if row is None:
            raise KeyError(f"unknown case {case_id}")
        self._conn = conn
        self._as_of = row["opened_at"]
        self._customer_id = row["customer_id"]
        self._order_id = row["order_id"]
        # Explicit list: a new column (such as human_decision) never reaches the agent by accident.
        self.case = {k: row[k] for k in ("id", "opened_at", "type", "amount_paise", "message")}
        self.case["has_photo"] = bool(row["has_photo"])

    def _events(self, entity, entity_id):
        rows = self._conn.execute(
            "SELECT ts, kind, data FROM events WHERE entity = ? AND entity_id = ? AND ts <= ? ORDER BY ts, id",
            (entity, entity_id, self._as_of))
        # Date arithmetic is done here, so no model has to.
        asked = date.fromisoformat(self._as_of[:10])
        return [{"ts": r["ts"], "kind": r["kind"],
                 "days_before_request": (asked - date.fromisoformat(r["ts"][:10])).days,
                 **json.loads(r["data"])} for r in rows]

    def order(self):
        return self._events("order", self._order_id)

    def customer_history(self):
        return self._events("customer", self._customer_id)

    def policy(self):
        row = self._conn.execute(
            "SELECT version, body FROM policies WHERE effective_from <= ? ORDER BY effective_from DESC LIMIT 1",
            (self._as_of,)).fetchone()
        return {"version": row["version"], **json.loads(row["body"])}
