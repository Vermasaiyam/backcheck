# BackCheck

Find out how often an AI agent would be wrong, and what that would cost, **before** it is allowed to act.

It replays past refund requests. The agent sees only what was known when each request was made, proposes
a decision, and is compared with what the human did. Each case type then gets a verdict: **automate**,
**suggest** or **human**.

> All data here is synthetic. The accuracy numbers show that the method works, not how any real
> business or model would perform.

## Run it

```bash
python3.12 -m venv .venv && .venv/bin/pip install -e '.[test]'
.venv/bin/backcheck generate          # 1,500 decided cases and 20 open ones
.venv/bin/backcheck replay            # free rule-based agent
.venv/bin/uvicorn backcheck.api:app   # API on 127.0.0.1:8000
cd web && npm ci && npm run dev       # dashboard on http://127.0.0.1:3000
```

## Use Claude

This costs money, so measure on a few cases first.

```bash
export ANTHROPIC_API_KEY=...          # or: ant auth login
.venv/bin/backcheck replay --agent claude --limit 20
```

The model is `claude-opus-5-6`; set `BACKCHECK_MODEL` to change it. A stopped run continues with `--run N`.

## Other commands

| Command | What it does |
|---|---|
| `backcheck replay --repeats 3` | Counts cases where the answer changes |
| `backcheck report 1` | Prints run 1's report |
| `backcheck compare 1 2` | Cases run 1 got right and run 2 gets wrong |
| `backcheck shadow` | Proposes on open cases; nothing is executed |
| `python -m backcheck.mcp_server` | Read-only MCP tools over the sample shop |

## How the time freeze works

History is an append-only `events` table. An agent reads it only through
[`Snapshot`](backcheck/snapshot.py), which filters to the case's date and to that case's order and customer,
and never includes the human's decision. A test plants fraud flags dated after a case and checks they stay
hidden.

## Verdict rules

| Verdict | Rule |
|---|---|
| automate | At least 30 cases, and the low end of the 95% range is 95% or more |
| suggest | Agreement 80% or more |
| human | Everything else, and every amount above ₹5,000 |

A case counts as agreed only if every repeat agreed, or a reviewer marked the agent as right.

## Limits

- Refunds only, on synthetic data.
- The API and dashboard have no login. Keep them on your own machine.
- The human decision is the yardstick until a reviewer says otherwise.

See [docs/PLAN.md](docs/PLAN.md) for the design and what was left for later.
