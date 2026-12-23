"""A ready-made dataset for showing the tool: two rule agents and one recorded Gemini run."""
import json
from pathlib import Path

from .agents import PolicyAgent, RulesAgent
from .generate import generate
from .replay import replay

# Real answers from gemini-3.1-flash-lite on 100 of these cases, saved so that no key is needed.
RECORDING = Path(__file__).with_name("demo_gemini.json")


def add_recording(conn):
    saved = json.loads(RECORDING.read_text())
    run_id = conn.execute("INSERT INTO runs (agent, model, prompt_hash, created_at) VALUES (?, ?, ?, ?) RETURNING id",
                          ("gemini", saved["model"], saved["prompt_hash"], saved["created_at"])).fetchone()[0]
    for d in saved["decisions"]:
        case = conn.execute("SELECT opened_at, amount_paise FROM cases WHERE id = ?", (d["case_id"],)).fetchone()
        # An answer is only worth showing against the very case it was given for.
        if case is None or [case["opened_at"], case["amount_paise"]] != d["case"]:
            raise ValueError("the recording no longer matches the generated data")
        conn.execute("INSERT INTO decisions VALUES (?, ?, 0, ?, ?, ?, ?, ?, ?)",
                     (run_id, d["case_id"], d["decision"], d["reason"], json.dumps(d["lookups"]),
                      d["input_tokens"], d["output_tokens"], d["seconds"]))
    conn.commit()
    return run_id


def build(conn):
    """Returns the run ids: Gemini, simple rules, full policy rules."""
    generate(conn, seed=13)
    return add_recording(conn), replay(conn, RulesAgent()), replay(conn, PolicyAgent())
