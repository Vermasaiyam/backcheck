import json
import os
from types import SimpleNamespace as NS

import pytest

from backcheck import db
from backcheck.agents import ClaudeAgent, RulesAgent
from backcheck.generate import generate
from backcheck.replay import replay
from backcheck.report import compare, gate, regressions, report, versus_text, wilson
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


def call(name, **data):
    return NS(type="tool_use", id="t1", name=name, input=data)


def test_claude_agent_reads_then_decides_without_future_data(conn):
    client = FakeClient(("tool_use", [call("get_customer_history")]),
                        ("tool_use", [call("submit_decision", decision="reject", reason="r")]))
    result = ClaudeAgent(client=client).decide(Snapshot(conn, future_flagged(conn)))
    assert (result.decision, result.lookups, result.input_tokens) == ("reject", ["get_customer_history"], 20)
    assert "fraud_flag" not in json.dumps(client.requests)


@pytest.mark.parametrize("turn", [("refusal", []), ("max_tokens", [call("submit_decision", decision="approve")]),
                                  ("tool_use", [call("submit_decision", decision="yes")])])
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
    turns = [("tool_use", [call("submit_decision", decision="escalate", reason="unsure")])] * 20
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
