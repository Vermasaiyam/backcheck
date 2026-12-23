# BackCheck

Find out how often an AI agent would be wrong, and what that would cost, **before** it is allowed to act.

It replays past refund requests. The agent sees only what was known when each request was made, proposes
a decision, and is compared with what the human did. Each case type then gets a verdict: **automate**,
**suggest** or **human**.

> All data here is synthetic. The accuracy numbers show that the method works, not how any real
> business or model would perform.

![The BackCheck dashboard: what it does, how a request is replayed, and the list of test runs](docs/dashboard.png)

## See the demo (no key needed)

You need Python 3.10 or newer and Node.js.

**1. Get the code and build the demo data**

```bash
git clone https://github.com/Vermasaiyam/backcheck.git && cd backcheck
python3 -m venv .venv && .venv/bin/pip install -e '.[test]'
.venv/bin/backcheck demo        # writes demo.db
```

**2. Start the API** (first terminal)

```bash
BACKCHECK_DB=demo.db .venv/bin/uvicorn backcheck.api:app
```

**3. Start the dashboard** (second terminal, in the same folder), then open http://127.0.0.1:3000

```bash
cd web && npm ci && npm run dev
```

**4. Walk through it**

| Step | Where | What you see |
|---|---|---|
| 1 | Overview | The idea: the agent sees nothing dated after the request |
| 2 | Run 3, Rollout plan | Nothing is ready at 95%. Choose 90%: 405 of 1,500 requests could be automated |
| 3 | Run 2 | Simple rules ignore the customer's history, so they match the person less often |
| 4 | Run 3, Disagreements | Open a case, read what was known that day, and mark who was right. The plan can change |
| 5 | Compare | Gemini against the full policy rules on the same 100 cases: the same answers |

The demo holds three finished runs: simple rules and the full written policy on 1,500 requests, and a
recording of real `gemini-3.1-flash-lite` answers on 100 of them. At 95% nothing is ready because the
simulated staff make mistakes on purpose. On a policy this clear, plain code does as well as the model;
BackCheck shows that with numbers.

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

To compare Claude with the free agent on the same cases, then look at the **Compare** page:

```bash
.venv/bin/backcheck check               # free: is the key working?
.venv/bin/backcheck versus --limit 20
```

The 20 cases are chosen on purpose, not at random: they include every reason and both kinds of trap
(a fraud flag raised after the request, and a message telling the agent to approve). So their agreement
is a stress test, not an estimate for all cases.

## Use Gemini

Put `GEMINI_API_KEY=...` in a `.env` file here (Git ignores it), then:

```bash
.venv/bin/backcheck check --with gemini
.venv/bin/backcheck versus --with gemini --limit 20
```

The model is `gemini-3.5-flash-lite`; set `BACKCHECK_GEMINI_MODEL` to change it. On a free-tier key, Google
may use what you send to improve its products, so send only synthetic data.

## Login, Postgres, Docker

| Setting | Effect |
|---|---|
| `BACKCHECK_PASSWORD` | The dashboard asks for this password (any user name) |
| `BACKCHECK_TOKEN` | The API requires it; set the same value for the dashboard |
| `BACKCHECK_DB` | A file path, or a `postgresql://` URL (`pip install -e '.[postgres]'`) |

```bash
BACKCHECK_TOKEN=change-me BACKCHECK_PASSWORD=change-me docker compose up --build
docker compose exec api backcheck generate
docker compose exec api backcheck replay
```

## Deploy to AWS

[infra/main.tf](infra/main.tf) makes one machine with no way in from the internet. CI checks that the
file is valid; **it has not been applied to a real account**, and applying it costs money.

```bash
aws ssm put-parameter --name /backcheck/secret --type SecureString --value "$(openssl rand -hex 24)"
# push both images to ECR, then:
cd infra && terraform init && terraform apply -var api_image=... -var web_image=...
aws ssm start-session --target <instance_id> --document-name AWS-StartPortForwardingSession \
  --parameters portNumber=3000,localPortNumber=3000
```

## Tests

```bash
.venv/bin/pytest                      # logic, API, agent loop
cd web && npm run build && cd .. && .venv/bin/playwright install chromium && .venv/bin/pytest e2e
```

## Dashboard

| Page | What it answers |
|---|---|
| Report | Which case types are ready, and how wide is the uncertainty? |
| Disagreements | Who was right, the person or the agent? |
| All cases | What did the agent see and look up for any one request? |
| Rollout plan | At my bar, what could be switched on, what money does it cover, and how far off is the rest? |
| Compare | What changed between two agents on the same cases? |

Every run can be downloaded as CSV, and a printed page leaves out the menus.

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

## Two guards on a model

- Code counts the days between each event and the request, so the model does no date arithmetic.
- A second request reads only the model's written reason. If it concludes something other than the recorded
  decision, the case goes to a person. This costs one more request per case. It catches a mismatch, not a
  reason that is wrong in the first place.

## Measured results (23 December 2026)

100 synthetic cases per run, one answer per case. "Policy" is the written policy applied exactly; "person" is
the simulated staff decision, which includes deliberate mistakes.

| Run | Agent | Matched person | Matched policy | Money decided against policy | Sent to a person |
|---|---|---|---|---|---|
| Seed 11 | rules | 93 | 97 | 3 cases | 0 |
| Seed 11 | gemini-3.5-flash-lite, before the field fix | 88 | 92 | none | 8 |
| Seed 13 | rules | 84 | 94 | 6 cases | 0 |
| Seed 13 | gemini-3.1-flash-lite, after the field fix | 90 | 100 | none | 0 |

All 8 cases sent to a person on seed 11 had the same cause: Gemini writes fields in alphabetical order, so
`decision` was filled in before `reason`. The field is now `verdict`, and those 8 cases then matched.

Read these with care: the two Gemini runs use different models and data, so they are not a before and after
on the same test. Each case was answered once, the policy is small, and the data comes from this project's
own generator. Claude has not been run against its real API.

## Verdict rules

| Verdict | Rule |
|---|---|
| automate | At least 30 cases, and the low end of the 95% range is 95% or more |
| suggest | Agreement 80% or more |
| human | Everything else, and every amount above ₹5,000 |

A case counts as agreed only if every repeat agreed, or a reviewer marked the agent as right.

## Limits

- Refunds only, on synthetic data.
- One shared password, no user accounts or HTTPS. Do not expose it to the internet.
- The human decision is the yardstick until a reviewer says otherwise.

See [docs/PLAN.md](docs/PLAN.md) for the design and what was left for later.
