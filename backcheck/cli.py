import argparse
import os

from . import db, demo
from .agents import AGENTS
from .generate import generate
from .replay import replay, start_run

KEY_NAMES = {"claude": "ANTHROPIC_API_KEY", "gemini": "GEMINI_API_KEY"}
from .report import compare, regressions, report, to_text, versus_text


def load_env(path=".env"):
    """KEY=value lines; anything already set in the shell wins."""
    if os.path.exists(path):
        with open(path) as lines:
            for line in lines:
                key, sep, value = line.strip().removeprefix("export ").partition("=")
                if sep and not key.startswith("#"):
                    os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def stopped(error, agent, run_id, mixed_limit):
    """Decided cases are already saved, so say how to carry on."""
    again = f"backcheck replay --agent {agent} --run {run_id}"
    if mixed_limit:
        again += f" --limit {mixed_limit} --mix"
    return f"Stopped: {str(error)[:300]}\nDecided cases are saved. Carry on with:\n  {again}\n"


def main(argv=None):
    if argv is None:
        load_env()
    parser = argparse.ArgumentParser(prog="backcheck", description="Backtest an agent on past refund cases.")
    parser.add_argument("--db", default=db.DB_PATH)
    sub = parser.add_subparsers(dest="command", required=True)
    gen = sub.add_parser("generate", help="create synthetic data in a new database")
    gen.add_argument("--count", type=int, default=1500)
    gen.add_argument("--seed", type=int, default=7)
    for name, text in (("replay", "decide past cases"), ("shadow", "propose on undecided cases")):
        p = sub.add_parser(name, help=text)
        p.add_argument("--agent", choices=AGENTS, default="rules")
        p.add_argument("--run", type=int, help="resume this run")
        p.add_argument("--limit", type=int, help="only the first N cases")
        p.add_argument("--repeats", type=int, default=1)
        p.add_argument("--mix", action="store_true", help="with --limit: the same case pick as versus")
    sub.add_parser("demo", help="a ready dataset with three finished runs, in demo.db; needs no key")
    sub.add_parser("report").add_argument("run", type=int)
    cmp_parser = sub.add_parser("compare", help="cases that got worse between two runs")
    cmp_parser.add_argument("old", type=int)
    cmp_parser.add_argument("new", type=int)
    vs = sub.add_parser("versus", help="rules against a model on the same cases (may cost money)")
    vs.add_argument("--limit", type=int, default=20)
    vs.add_argument("--repeats", type=int, default=1)
    vs.add_argument("--with", dest="model_agent", choices=["claude", "gemini"], default="claude")
    chk = sub.add_parser("check", help="test a model's key for free")
    chk.add_argument("--with", dest="model_agent", choices=["claude", "gemini"], default="claude")
    args = parser.parse_args(argv)

    if args.command == "generate" and os.path.exists(args.db):
        parser.error(f"{args.db} already exists; delete it or pass --db")
    if args.command == "check":
        try:
            agent = AGENTS[args.model_agent]()
            agent.check()
        except Exception as error:
            parser.exit(2, f"{args.model_agent} is not reachable: {error}\nPut {KEY_NAMES[args.model_agent]} in .env or the shell.\n")
        print(f"ok: {agent.model} answers with these credentials")
        return
    if args.command == "demo":
        path = "demo.db" if args.db == db.DB_PATH else args.db
        if os.path.exists(path):
            parser.error(f"{path} already exists; delete it first")
        demo.build(db.connect(path))
        print(f"created {path}. Show it with:\n  BACKCHECK_DB={path} uvicorn backcheck.api:app")
        return
    conn = db.connect(args.db)
    if args.command == "generate" and conn.execute("SELECT 1 FROM cases LIMIT 1").fetchone():
        parser.error("that database already has cases")
    if args.command == "generate":
        generate(conn, count=args.count, seed=args.seed)
        print(f"created {args.db}")
    elif args.command in ("replay", "shadow"):
        shadow = args.command == "shadow"
        agent = AGENTS[args.agent]()
        run_id = start_run(conn, agent, args.run)
        # Printed first, so a run that stops half way can be picked up again.
        print(f"run {run_id} (resume with --run {run_id})", flush=True)
        try:
            replay(conn, agent, run_id, args.repeats, args.limit, shadow, args.mix)
        except Exception as error:
            parser.exit(1, stopped(error, args.agent, run_id, args.limit if args.mix else None))
        if shadow:
            for row in conn.execute("SELECT case_id, decision, reason FROM decisions WHERE run_id = ?", (run_id,)):
                print(f"{row['case_id']}  {row['decision']:<9} {row['reason']}")
        else:
            print(to_text(report(conn, run_id)))
    elif args.command == "versus":
        try:
            challenger = AGENTS[args.model_agent]()
            runs = []
            for agent in (AGENTS["rules"](), challenger):
                runs.append(start_run(conn, agent))
                print(f"run {runs[-1]}: {agent.model}", flush=True)
                replay(conn, agent, runs[-1], args.repeats, args.limit, mix=True)
        except Exception as error:
            # Don't leave runs with nothing in them on the dashboard.
            for run_id in runs:
                if not conn.execute("SELECT 1 FROM decisions WHERE run_id = ?", (run_id,)).fetchone():
                    conn.execute("DELETE FROM runs WHERE id = ?", (run_id,))
            conn.commit()
            if "auth" not in str(error).lower() and "api_key" not in str(error).lower():
                if len(runs) < 2:
                    raise
                parser.exit(1, stopped(error, args.model_agent, runs[-1], args.limit))
            parser.exit(2, f"No working credentials. Put {KEY_NAMES[args.model_agent]} in .env or the shell.\n")
        print(versus_text(compare(conn, *runs)))
    elif args.command == "report":
        print(to_text(report(conn, args.run)))
    else:
        worse = regressions(conn, args.old, args.new)
        print(f"{len(worse)} cases got worse")
        for case in worse:
            print(f"{case['id']}  {case['type']}  human {case['human']}, now {case['agent']}")


if __name__ == "__main__":
    main()
