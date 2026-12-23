"""Local API for the dashboard. It has no login: keep it on 127.0.0.1."""
from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from . import db
from .report import disagreements, report
from .snapshot import Snapshot

app = FastAPI(title="BackCheck")


class Review(BaseModel):
    case_id: str
    right_side: Literal["human", "agent"]


def _run(conn, run_id):
    if conn.execute("SELECT 1 FROM runs WHERE id = ?", (run_id,)).fetchone() is None:
        raise HTTPException(404, "unknown run")


@app.get("/api/runs")
def runs():
    return [dict(r) for r in db.connect().execute("SELECT * FROM runs ORDER BY id DESC")]


@app.get("/api/runs/{run_id}/report")
def run_report(run_id: int):
    conn = db.connect()
    _run(conn, run_id)
    return report(conn, run_id)


@app.get("/api/runs/{run_id}/disagreements")
def run_disagreements(run_id: int, limit: int = 50):
    conn = db.connect()
    _run(conn, run_id)
    items = disagreements(conn, run_id)
    page = items[:max(0, min(limit, 200))]
    for item in page:
        snap = Snapshot(conn, item["id"])
        item.update(message=snap.case["message"], has_photo=snap.case["has_photo"],
                    opened_at=snap.case["opened_at"], policy=snap.policy()["version"],
                    order=snap.order(), history=snap.customer_history())
    return {"total": len(items), "items": page}


@app.post("/api/runs/{run_id}/reviews")
def review(run_id: int, body: Review):
    conn = db.connect()
    if conn.execute("SELECT 1 FROM decisions WHERE run_id = ? AND case_id = ?",
                    (run_id, body.case_id)).fetchone() is None:
        raise HTTPException(404, "that run has no decision for that case")
    with conn:
        conn.execute("INSERT OR REPLACE INTO reviews VALUES (?, ?, ?)", (run_id, body.case_id, body.right_side))
    return {"ok": True}
