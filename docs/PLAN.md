# BackCheck: plan

## Goal
Show how often an AI agent would be wrong, and what that would cost, before it is allowed to act.
First workflow: refund approval. All data is synthetic.

## Rules that must always hold
1. The agent sees only what existed when the case was opened.
2. The agent can never write to the business system. It only records a proposal.
3. Money is stored and added as whole paise (integers).
4. The human's decision is never visible to the agent.

## Design
| Part | Choice |
|---|---|
| History | Append-only `events` table with timestamps; reads go through `Snapshot(as_of)` |
| Policy | Versioned by effective date |
| Agents | `rules` (free, deterministic baseline) and `claude` (Claude API with read-only tools) |
| Replay | CLI; resumable, a finished (run, case, repeat) is skipped |
| Score | Agreement with a 95% Wilson interval, money at risk, flip rate, tokens |
| Gate | automate: n >= 30 and lower bound >= 95%. suggest: agreement >= 80%. else human. Above Rs 5,000 always human |
| Review | A person marks who was right on each disagreement |
| Shadow | Undecided cases get a proposal, nothing is executed |
| Interfaces | FastAPI (localhost), Next.js dashboard, MCP server with read-only lookups |
| Storage | SQLite |

## Milestones
1. Data, snapshot, and a test proving future data cannot be read
2. Agents and replay
3. Scoring, gate, report
4. API and dashboard
5. Shadow mode, MCP server, Docker, CI

## Left for later
| Item | Add when |
|---|---|
| Postgres | More than one writer, or a real deployment |
| Job queue (Temporal) | Replays no longer fit one process |
| pgvector policy search | Policies are too long to pass whole |
| Terraform / AWS | There is somewhere real to deploy it |
| Login | The API leaves localhost |
