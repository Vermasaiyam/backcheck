import json
import time

from .snapshot import Snapshot


def start_run(conn, agent, run_id=None):
    if run_id is None:
        run_id = conn.execute("INSERT INTO runs (agent, model, prompt_hash) VALUES (?, ?, ?) RETURNING id",
                              (agent.name, agent.model, agent.prompt_hash)).fetchone()[0]
        conn.commit()
        return run_id
    row = conn.execute("SELECT agent, model, prompt_hash FROM runs WHERE id = ?", (run_id,)).fetchone()
    if row is None or tuple(row) != (agent.name, agent.model, agent.prompt_hash):
        raise ValueError(f"run {run_id} does not exist or used a different agent, model or prompt")
    return run_id


def replay(conn, agent, run_id=None, repeats=1, limit=None, shadow=False):
    """Decide cases. shadow=True takes the ones no human has decided yet. Resumable."""
    run_id = start_run(conn, agent, run_id)
    condition = "IS NULL" if shadow else "IS NOT NULL"
    ids = [r[0] for r in conn.execute(
        f"SELECT id FROM cases WHERE human_decision {condition} ORDER BY id LIMIT ?",
        (2**62 if limit is None else limit,))]
    done = {(r[0], r[1]) for r in conn.execute("SELECT case_id, repeat FROM decisions WHERE run_id = ?", (run_id,))}
    for case_id in ids:
        for repeat in range(repeats):
            if (case_id, repeat) in done:
                continue
            started = time.monotonic()
            r = agent.decide(Snapshot(conn, case_id))
            conn.execute("INSERT INTO decisions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                         (run_id, case_id, repeat, r.decision, r.reason, json.dumps(r.lookups),
                          r.input_tokens, r.output_tokens, time.monotonic() - started))
            # Commit each one: a paid decision must survive a crash.
            conn.commit()
    return run_id
