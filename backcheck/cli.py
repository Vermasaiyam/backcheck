import argparse
import os

from . import db
from .agents import AGENTS
from .generate import generate
from .replay import replay, start_run
from .report import regressions, report, to_text


def main(argv=None):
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
    sub.add_parser("report").add_argument("run", type=int)
    cmp_parser = sub.add_parser("compare", help="cases that got worse between two runs")
    cmp_parser.add_argument("old", type=int)
    cmp_parser.add_argument("new", type=int)
    args = parser.parse_args(argv)

    if args.command == "generate" and os.path.exists(args.db):
        parser.error(f"{args.db} already exists; delete it or pass --db")
    conn = db.connect(args.db)
    if args.command == "generate":
        generate(conn, count=args.count, seed=args.seed)
        print(f"created {args.db}")
    elif args.command in ("replay", "shadow"):
        shadow = args.command == "shadow"
        agent = AGENTS[args.agent]()
        run_id = start_run(conn, agent, args.run)
        # Printed first, so a run that stops half way can be picked up again.
        print(f"run {run_id} (resume with --run {run_id})", flush=True)
        replay(conn, agent, run_id, args.repeats, args.limit, shadow)
        if shadow:
            for row in conn.execute("SELECT case_id, decision, reason FROM decisions WHERE run_id = ?", (run_id,)):
                print(f"{row['case_id']}  {row['decision']:<9} {row['reason']}")
        else:
            print(to_text(report(conn, run_id)))
    elif args.command == "report":
        print(to_text(report(conn, args.run)))
    else:
        worse = regressions(conn, args.old, args.new)
        print(f"{len(worse)} cases got worse")
        for case in worse:
            print(f"{case['id']}  {case['type']}  human {case['human']}, now {case['agent']}")


if __name__ == "__main__":
    main()
