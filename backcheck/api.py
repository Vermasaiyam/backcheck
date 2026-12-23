"""API for the dashboard. Set BACKCHECK_TOKEN before it listens anywhere but 127.0.0.1."""
import os
import secrets
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from . import db
from .report import compare, disagreements, report
from .snapshot import Snapshot

app = FastAPI(title="BackCheck")


@app.middleware("http")
async def require_token(request: Request, call_next):
    token = os.environ.get("BACKCHECK_TOKEN")
    sent = request.headers.get("authorization", "")
    if token and not secrets.compare_digest(sent.encode(), f"Bearer {token}".encode()):
        return JSONResponse({"detail": "missing or wrong token"}, status_code=401)
    return await call_next(request)


def database():
    conn = db.connect()
    try:
        yield conn
    finally:
        conn.close()


Db = Annotated[object, Depends(database)]


class Review(BaseModel):
    case_id: str
    right_side: Literal["human", "agent"]


def _run(conn, run_id):
    row = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "unknown run")
    return dict(row)


def _summary(conn, run):
    data = report(conn, run["id"])
    segments = data["segments"]
    return {**run, "cases": data["cases"], "agreed": data["agreed"],
            "wrong_approve_paise": sum(s["wrong_approve_paise"] for s in segments),
            "wrong_reject_paise": sum(s["wrong_reject_paise"] for s in segments),
            "automate": sum(s["gate"] == "automate" for s in segments), "segments": len(segments)}


@app.get("/api/runs")
def runs(conn: Db):
    rows = [dict(r) for r in conn.execute("SELECT * FROM runs ORDER BY id DESC")]
    return [_summary(conn, r) for r in rows]


@app.get("/api/runs/{run_id}/report")
def run_report(run_id: int, conn: Db):
    summary, data = _summary(conn, _run(conn, run_id)), report(conn, run_id)
    return {**summary, "rows": data["segments"], "traps": data["traps"], "cost_usd": data["cost_usd"]}


@app.get("/api/compare")
def compare_runs(a: int, b: int, conn: Db):
    _run(conn, a)
    _run(conn, b)
    return compare(conn, a, b)


@app.get("/api/runs/{run_id}/disagreements")
def run_disagreements(run_id: int, conn: Db, type: str | None = None, case: str | None = None):
    """The queue of disagreements, and everything known about the selected one."""
    _run(conn, run_id)
    queue = [c for c in disagreements(conn, run_id) if type in (None, c["type"])]
    keys = ("id", "type", "amount_paise", "human", "agent", "review")
    selected = next((c for c in queue if c["id"] == case), None)
    if selected is None:
        selected = next((c for c in queue if not c["review"]), queue[0] if queue else None)
    if selected:
        snap = Snapshot(conn, selected["id"])
        selected = {**{k: selected[k] for k in (*keys, "reason")}, **snap.case,
                    "policy": snap.policy(), "order": snap.order(), "history": snap.customer_history()}
    return {"queue": [{k: c[k] for k in keys} for c in queue], "selected": selected}


@app.post("/api/runs/{run_id}/reviews")
def review(run_id: int, body: Review, conn: Db):
    if conn.execute("SELECT 1 FROM decisions WHERE run_id = ? AND case_id = ?",
                    (run_id, body.case_id)).fetchone() is None:
        raise HTTPException(404, "that run has no decision for that case")
    conn.execute("INSERT INTO reviews VALUES (?, ?, ?) ON CONFLICT (run_id, case_id) "
                 "DO UPDATE SET right_side = excluded.right_side", (run_id, body.case_id, body.right_side))
    conn.commit()
    return {"ok": True}
