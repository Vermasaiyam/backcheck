import Link from "next/link";
import { api, type Comparison, type Run } from "../../lib/api";
import { agentName, label, rupees } from "../../lib/format";
import { Choices } from "../../lib/ui";

export const dynamic = "force-dynamic";

export default async function Compare({ searchParams }: { searchParams: Promise<{ a?: string; b?: string }> }) {
  const runs = await api<Run[]>("/runs");
  const { a, b } = await searchParams;
  const first = Number(a) || runs.at(-1)?.id;
  const second = Number(b) || runs[0]?.id;
  if (runs.length < 2 || !first || !second) {
    return (
      <>
        <h1>Compare two runs</h1>
        <p className="lead">This needs at least two runs. <code>backcheck versus</code> makes a rules run and a Claude run on the same cases.</p>
      </>
    );
  }
  const data = await api<Comparison>(`/compare?a=${first}&b=${second}`);
  const rows: [string, (s: Comparison["a"]) => React.ReactNode][] = [
    ["Agreed with the person", (s) => `${s.agreed} of ${data.cases}`],
    ["Wrongly approved", (s) => rupees(s.wrong_approve_paise)],
    ["Wrongly rejected", (s) => rupees(s.wrong_reject_paise)],
    ["Passed to a person", (s) => s.escalated],
    ["Tokens used", (s) => s.tokens.toLocaleString("en-IN")],
    ["Time", (s) => `${s.seconds} s`],
    ["Cost at list price", (s) => (s.cost_usd === null ? "unknown" : `US$${s.cost_usd}`)],
    ["Trap cases decided like the person", (s) => s.traps.map((t) => `${t.agreed}/${t.cases}`).join(", ") || "none in this set"],
  ];
  return (
    <>
      <h1>Compare two runs</h1>
      <p className="lead muted">Put two agents side by side. Only the {data.cases} cases both of them decided are counted.</p>
      <div className="controls pickers">
        {(["a", "b"] as const).map((name) => (
          <Choices key={name} title={name === "a" ? "First run" : "Second run"} items={runs.map((r) => ({
            href: `/compare?a=${name === "a" ? r.id : first}&b=${name === "b" ? r.id : second}`,
            text: `${r.id} · ${agentName(r.model)}, ${r.cases}`,
            on: r.id === (name === "a" ? first : second),
          }))} />
        ))}
      </div>
      <div className="scroll sheet">
        <table>
          <thead>
            <tr><th></th><th>Run {data.a.run_id}: {agentName(data.a.model)}</th><th>Run {data.b.run_id}: {agentName(data.b.model)}</th></tr>
          </thead>
          <tbody>
            {rows.map(([name, value]) => (
              <tr key={name}><td>{name}</td><td>{value(data.a)}</td><td>{value(data.b)}</td></tr>
            ))}
          </tbody>
        </table>
      </div>
      <h2>Cases they answered differently ({data.differ.length})</h2>
      {data.differ.length > 0 && (
        <div className="scroll sheet">
          <table>
            <thead>
              <tr><th>Case</th><th>Reason</th><th className="num">Amount</th><th>Person</th><th>First</th><th>Second</th><th>Why (second)</th></tr>
            </thead>
            <tbody>
              {data.differ.slice(0, 100).map((c) => (
                <tr key={c.id}>
                  <td><Link href={`/runs/${data.b.run_id}/review?case=${c.id}`}>{c.id}</Link></td>
                  <td>{label(c.type)}</td>
                  <td className="num">{rupees(c.amount_paise)}</td>
                  <td>{label(c.human)}</td><td>{label(c.a)}</td><td>{label(c.b)}</td><td className="why" title={c.b_reason}><span>{c.b_reason}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
