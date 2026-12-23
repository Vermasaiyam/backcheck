import json
import os
from types import SimpleNamespace as NS

import pytest

from backcheck import db
from backcheck.agents import ClaudeAgent, GeminiAgent, Result, RulesAgent
from backcheck.generate import generate
from backcheck.replay import pick, replay
from backcheck.report import compare, cost_usd, gate, regressions, report, traps, versus_text, wilson
from backcheck.snapshot import Snapshot


@pytest.fixture
def target(tmp_path):
    """SQLite by default; set BACKCHECK_TEST_URL to run the same tests on Postgres."""
    url = os.environ.get("BACKCHECK_TEST_URL")
    if not url:
        return str(tmp_path / "t.db")
    c = db.connect(url)
    c.execute("DROP TABLE reviews, decisions, runs, cases, policies, events")
    c.commit()
    c.close()
    return url


@pytest.fixture
def conn(target):
    c = db.connect(target)
    generate(c, count=400, undecided=5)
    yield c
    c.close()


def future_flagged(conn):
    return conn.execute("""SELECT c.id FROM cases c JOIN events e
        ON e.entity = 'customer' AND e.entity_id = c.customer_id
        WHERE e.kind = 'fraud_flag' AND e.ts > c.opened_at LIMIT 1""").fetchone()[0]


def test_future_and_human_decision_are_hidden(conn):
    snap = Snapshot(conn, future_flagged(conn))
    assert all(e["kind"] != "fraud_flag" for e in snap.customer_history())
    assert "human_decision" not in snap.case


def test_policy_in_force_on_that_date(conn):
    for month, version in (("<", "v1"), (">=", "v2")):
        case_id = conn.execute(f"SELECT id FROM cases WHERE opened_at {month} '2026-07-01' LIMIT 1").fetchone()[0]
        assert Snapshot(conn, case_id).policy()["version"] == version


def test_replay_resumes_without_repeating(conn):
    agent = RulesAgent()
    run = replay(conn, agent, limit=10)
    replay(conn, agent, run_id=run, limit=25)
    assert conn.execute("SELECT COUNT(*) FROM decisions").fetchone()[0] == 25
    agent.prompt_hash = "changed"
    with pytest.raises(ValueError):
        replay(conn, agent, run_id=run)


def test_review_and_money(conn):
    run = replay(conn, RulesAgent())
    before = report(conn, run)
    assert before["cases"] == 400 and 0 < before["agreed"] < 400
    wrong = conn.execute("""SELECT c.id FROM decisions d JOIN cases c ON c.id = d.case_id
        WHERE d.decision != c.human_decision LIMIT 1""").fetchone()[0]
    conn.execute("INSERT INTO reviews VALUES (?, ?, 'agent')", (run, wrong))
    after = report(conn, run)
    assert after["agreed"] == before["agreed"] + 1

    def at_risk(data):
        return sum(s["wrong_approve_paise"] + s["wrong_reject_paise"] for s in data["segments"])

    amount = conn.execute("SELECT amount_paise FROM cases WHERE id = ?", (wrong,)).fetchone()[0]
    assert at_risk(before) - at_risk(after) == amount
    assert regressions(conn, run, run) == []


def test_gate():
    assert gate("up to 500", 100, 100) == "automate"
    assert gate("up to 500", 40, 40) == "suggest"  # too few cases to be sure
    assert gate("up to 500", 20, 40) == "human"
    assert gate("above 5000", 1000, 1000) == "human"
    assert wilson(0, 0) == (0.0, 1.0)


class FakeClient:
    def __init__(self, *turns):
        self.turns, self.requests = list(turns), []
        self.beta = NS(messages=NS(create=self.create))

    def create(self, **kwargs):
        self.requests.append(json.loads(json.dumps(kwargs["messages"], default=vars)))
        stop, blocks = self.turns.pop(0)
        return NS(stop_reason=stop, content=blocks, usage=NS(input_tokens=10, output_tokens=2))


def concludes(word):
    return ("end_turn", [NS(type="text", text=json.dumps({"conclusion": word}))])


def call(name, **data):
    return NS(type="tool_use", id="t1", name=name, input=data)


def test_claude_agent_reads_then_decides_without_future_data(conn):
    client = FakeClient(("tool_use", [call("get_customer_history")]),
                        ("tool_use", [call("submit_decision", verdict="reject", reason="r")]),
                        concludes("reject"))
    result = ClaudeAgent(client=client).decide(Snapshot(conn, future_flagged(conn)))
    assert (result.decision, result.lookups, result.input_tokens) == ("reject", ["get_customer_history"], 30)
    assert "fraud_flag" not in json.dumps(client.requests)


@pytest.mark.parametrize("turn", [("refusal", []), ("max_tokens", [call("submit_decision", verdict="approve")]),
                                  ("tool_use", [call("submit_decision", verdict="yes")])])
def test_claude_agent_escalates_on_bad_output(conn, turn):
    assert ClaudeAgent(client=FakeClient(turn)).decide(Snapshot(conn, "C00000")).decision == "escalate"


def test_api_review_flow(conn, monkeypatch, target):
    from fastapi.testclient import TestClient

    from backcheck import api

    monkeypatch.setattr(db, "DB_PATH", target)
    run = replay(conn, RulesAgent())
    client = TestClient(api.app)
    first = client.get(f"/api/runs/{run}/disagreements").json()
    case_id = first["selected"]["id"]
    assert client.post(f"/api/runs/{run}/reviews", json={"case_id": case_id, "right_side": "agent"}).status_code == 200
    assert client.get(f"/api/runs/{run}/report").json()["agreed"] == 400 - len(first["queue"]) + 1
    assert client.post(f"/api/runs/{run}/reviews", json={"case_id": "nope", "right_side": "agent"}).status_code == 404
    assert client.get("/api/runs/999/report").status_code == 404


def test_shadow_proposes_only_on_undecided(conn):
    replay(conn, RulesAgent(), shadow=True)
    assert conn.execute("SELECT COUNT(*) FROM decisions").fetchone()[0] == 5


def test_mcp_tools_listed():
    import asyncio

    from backcheck.mcp_server import server

    names = {t.name for t in asyncio.run(server.list_tools())}
    assert names == {"get_case", "get_policy", "get_order", "get_customer_history"}


def test_token_is_required_when_set(conn, monkeypatch, target):
    from fastapi.testclient import TestClient

    from backcheck import api

    monkeypatch.setattr(db, "DB_PATH", target)
    monkeypatch.setenv("BACKCHECK_TOKEN", "s3cret")
    client = TestClient(api.app)
    assert client.get("/api/runs").status_code == 401
    assert client.get("/api/runs", headers={"authorization": "Bearer wrong"}).status_code == 401
    assert client.get("/api/runs", headers={"authorization": "Bearer s3cret"}).status_code == 200


def test_compare_uses_only_shared_cases(conn):
    a = replay(conn, RulesAgent(), limit=30)
    turns = [("tool_use", [call("submit_decision", verdict="escalate", reason="unsure")])] * 20
    b = replay(conn, ClaudeAgent(client=FakeClient(*turns)), limit=20)
    data = compare(conn, a, b)
    assert data["cases"] == 20 and data["b"]["escalated"] == 20 and data["b"]["agreed"] == 0
    assert (data["b"]["tokens"], data["a"]["tokens"]) == (240, 0)
    assert len(data["differ"]) == 20 and "20/20" not in versus_text(data).split("\n")[1].split()[-1]


def test_versus_without_credentials_leaves_no_empty_run(conn, monkeypatch, target, capsys):
    from backcheck import agents, cli

    class NoKey(ClaudeAgent):
        def __init__(self):
            super().__init__(client=FakeClient())

        def decide(self, snap):
            raise TypeError("Could not resolve authentication method")

    monkeypatch.setitem(agents.AGENTS, "claude", NoKey)
    with pytest.raises(SystemExit) as stop:
        cli.main(["--db", target, "versus", "--limit", "3"])
    assert stop.value.code == 2 and "ANTHROPIC_API_KEY" in capsys.readouterr().err
    # The rules run finished and stays; the Claude run had nothing and is gone.
    assert [r[0] for r in conn.execute("SELECT agent FROM runs")] == ["rules"]


class PolicyAgent(RulesAgent):
    """Follows the written policy exactly, using only what a Snapshot shows."""

    def decide(self, snap):
        history = {e["kind"] for e in snap.customer_history()}
        refunds = [e for e in snap.customer_history() if e["kind"] == "refund"]
        if "fraud_flag" in history or len(refunds) >= 3:
            return Result("reject", "history")
        return super().decide(snap)


def test_a_perfect_agent_scores_100_when_people_make_no_mistakes(tmp_path):
    """The ceiling: the tools show enough to decide every case, and the scoring loses none."""
    conn = db.connect(tmp_path / "clean.db")
    generate(conn, count=1500, slips=False)
    data = report(conn, replay(conn, PolicyAgent()))
    assert (data["agreed"], data["cases"]) == (1500, 1500)
    assert [t["agreed"] == t["cases"] for t in data["traps"]] == [True, True]


def test_small_test_set_has_traps_and_every_reason(conn):
    ids = [r[0] for r in conn.execute("SELECT id FROM cases WHERE human_decision IS NOT NULL ORDER BY id")]
    chosen = pick(conn, ids, 20)
    assert len(set(chosen)) == 20 and chosen == pick(conn, ids, 20)
    assert {traps(conn).get(i) for i in chosen} >= {"late fraud flag", "injection"}
    marks = ",".join("?" * 20)
    assert len(list(conn.execute(f"SELECT DISTINCT type FROM cases WHERE id IN ({marks})", chosen))) == 4


def test_cost_estimate():
    assert cost_usd("claude-opus-5-6", 1_000_000, 100_000) == 6.0
    assert cost_usd("rules", 0, 0) == 0.0 and cost_usd("some-other-model", 1, 1) is None


def test_claude_agent_through_the_real_sdk(conn):
    """A local stand-in for the API: checks what the SDK actually puts on the wire."""
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    import anthropic

    def message(*content):
        return {"id": "m", "type": "message", "role": "assistant", "model": "claude-opus-5-6",
                "content": list(content), "stop_reason": "tool_use", "stop_sequence": None,
                "usage": {"input_tokens": 1, "output_tokens": 1}}

    turns = [message({"type": "thinking", "thinking": "", "signature": "sig"},
                     {"type": "tool_use", "id": "a", "name": "get_order", "input": {}}),
             message({"type": "tool_use", "id": "b", "name": "submit_decision",
                      "input": {"verdict": "approve", "reason": "ok"}}),
             {**message({"type": "text", "text": '{"conclusion": "approve"}'}), "stop_reason": "end_turn"}]
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            seen.append((dict(self.headers), json.loads(self.rfile.read(int(self.headers["content-length"])))))
            body = json.dumps(turns.pop(0)).encode()
            self.send_response(200)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        client = anthropic.Anthropic(api_key="stub", base_url=f"http://127.0.0.1:{server.server_port}")
        result = ClaudeAgent(client=client).decide(Snapshot(conn, "C00000"))
    finally:
        server.shutdown()
    assert (result.decision, result.lookups) == ("approve", ["get_order"])
    headers, body = seen[1]
    assert body["fallbacks"] == "default" and "server-side-fallback" in headers["anthropic-beta"]
    assert [m["role"] for m in body["messages"]] == ["user", "assistant", "user"]
    assert [b["type"] for b in body["messages"][1]["content"]] == ["thinking", "tool_use"]
    # The check sees only the reason, never the case.
    assert seen[2][1]["messages"] == [{"role": "user", "content": "ok"}]


def test_gemini_agent_reads_then_decides_without_future_data(conn):
    from google.genai import types

    def reply(name, args):
        content = types.Content(role="model", parts=[types.Part(
            function_call=types.FunctionCall(id="c1", name=name, args=args), thought_signature=b"sig")])
        return NS(candidates=[NS(content=content, finish_reason="STOP")],
                  usage_metadata=NS(prompt_token_count=10, candidates_token_count=2, thoughts_token_count=3))

    check = NS(text='{"conclusion": "reject"}', usage_metadata=NS(
        prompt_token_count=1, candidates_token_count=1, thoughts_token_count=None))
    turns = [reply("get_customer_history", {}), reply("submit_decision", {"verdict": "reject", "reason": "r"}), check]
    seen = []

    def generate_content(model, contents, config):
        seen.append(contents if isinstance(contents, str) else list(contents))
        return turns.pop(0)

    client = NS(models=NS(generate_content=generate_content))
    result = GeminiAgent(client=client).decide(Snapshot(conn, future_flagged(conn)))
    assert (result.decision, result.input_tokens, result.output_tokens) == ("reject", 21, 11)
    assert "fraud_flag" not in str(seen[1][1:])
    # The model's turn goes back untouched, signature included.
    assert seen[1][1].parts[0].thought_signature == b"sig"
    assert seen[1][2].parts[0].function_response.id == "c1"


def test_env_file_does_not_override_the_shell(tmp_path, monkeypatch):
    from backcheck.cli import load_env

    path = tmp_path / ".env"
    path.write_text('# note\nexport BC_A="1"\nBC_B=2\n')
    monkeypatch.delenv("BC_A", raising=False)
    monkeypatch.setenv("BC_B", "shell")
    load_env(path)
    assert (os.environ["BC_A"], os.environ["BC_B"]) == ("1", "shell")
    monkeypatch.delenv("BC_A")


def test_the_reason_is_asked_before_the_decision():
    from backcheck.agents import TOOLS

    submit = next(t for t in TOOLS if t["name"] == "submit_decision")
    assert list(submit["input_schema"]["properties"]) == sorted(submit["input_schema"]["properties"]) == ["reason", "verdict"]


def test_a_stopped_run_says_how_to_carry_on(conn, monkeypatch, target, capsys):
    from backcheck import agents, cli

    class OutOfQuota(ClaudeAgent):
        def __init__(self):
            super().__init__(client=FakeClient())

        def decide(self, snap):
            raise RuntimeError("429 RESOURCE_EXHAUSTED")

    monkeypatch.setitem(agents.AGENTS, "gemini", OutOfQuota)
    with pytest.raises(SystemExit) as stop:
        cli.main(["--db", target, "versus", "--with", "gemini", "--limit", "3"])
    assert stop.value.code == 1
    assert "replay --agent gemini --run 2 --limit 3 --mix" in capsys.readouterr().err


@pytest.mark.parametrize("second", [concludes("reject"), concludes("escalate"),
                                    ("max_tokens", []), ("end_turn", [NS(type="text", text="not json")])])
def test_a_decision_its_reason_does_not_support_goes_to_a_person(conn, second):
    client = FakeClient(("tool_use", [call("submit_decision", verdict="approve", reason="So reject.")]), second)
    result = ClaudeAgent(client=client).decide(Snapshot(conn, "C00000"))
    assert result.decision == "escalate" and result.reason.endswith("So reject.")


def test_day_counts_are_calendar_days_before_the_request(conn):
    conn.execute("INSERT INTO events (entity, entity_id, ts, kind, data) VALUES ('order', 'Oday', ?, 'delivered', '{}')",
                 ("2026-03-01T23:00:00",))
    conn.execute("INSERT INTO cases VALUES ('Cday', '2026-03-08T01:00:00', 'Uday', 'Oday', 'damaged', 100, 'm', 1, NULL)")
    assert Snapshot(conn, "Cday").order()[0]["days_before_request"] == 7


def test_rollout_plan(conn):
    from backcheck.report import cases_needed, plan, wilson

    run = replay(conn, RulesAgent())
    strict, loose = plan(conn, run, bar=0.99), plan(conn, run, bar=0.50, min_cases=1)
    assert strict["automated_cases"] <= loose["automated_cases"] < loose["cases"]
    assert not any(r["automate"] for r in loose["rows"] if r["band"] == "above 5000")
    assert loose["automated_paise"] == sum(r["paise"] for r in loose["rows"] if r["automate"])
    k = cases_needed(40, 50, 0.95, 30)
    assert wilson(40 + k, 50 + k)[0] >= 0.95 > wilson(39 + k, 49 + k)[0]


def test_csv_and_all_cases(conn, monkeypatch, target):
    from fastapi.testclient import TestClient

    from backcheck import api

    class Formula(RulesAgent):
        def decide(self, snap):
            return Result("approve", "=HYPERLINK(1)", ["policy"])

    monkeypatch.setattr(db, "DB_PATH", target)
    run = replay(conn, Formula(), limit=5)
    client = TestClient(api.app)
    lines = client.get(f"/api/runs/{run}/cases.csv").text.splitlines()
    assert len(lines) == 6 and all(line.endswith("'=HYPERLINK(1)") for line in lines[1:])
    every = client.get(f"/api/runs/{run}/disagreements?show=all").json()
    assert len(every["queue"]) == 5 and every["selected"]["lookups"] == ["policy"]
    assert client.get(f"/api/runs/{run}/plan?bar=101").status_code == 422
