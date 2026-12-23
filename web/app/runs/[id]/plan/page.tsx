import Link from "next/link";
import { api, type Plan } from "../../../../lib/api";
import { label, percent, rupees } from "../../../../lib/format";
import { Tabs } from "../../../../lib/tabs";

type Props = { params: Promise<{ id: string }>; searchParams: Promise<{ bar?: string; min?: string }> };

const BARS = [90, 95, 98];
const MINIMUMS = [10, 30, 50, 100];
// Only the offered values reach the API, whatever the address bar says.
const offered = (value: string | undefined, list: number[], fallback: number) =>
  list.includes(Number(value)) ? Number(value) : fallback;

export default async function PlanPage({ params, searchParams }: Props) {
  const run = Number((await params).id) || 0;
  const query = await searchParams;
  const bar = offered(query.bar, BARS, 95);
  const min = offered(query.min, MINIMUMS, 30);
  const plan = await api<Plan>(`/runs/${run}/plan?bar=${bar}&min_cases=${min}`);
  const share = plan.cases ? plan.automated_cases / plan.cases : 0;
  // With nothing switched on, say which case type is nearest.
  const next = plan.rows.filter((r) => r.needed !== null).sort((a, b) => a.needed! - b.needed!)[0];
  return (
    <>
      <Tabs run={run} at="plan" />
      <h1>
        {plan.automated_cases === 0 ? `Nothing can be switched on at ${bar}% yet`
          : `The agent could take ${percent(share)} of requests at ${bar}%`}
      </h1>
      <p className="lead muted">
        Choose how sure you need to be. A case type is switched on when it has enough cases and even the low end of
        its likely agreement reaches your bar. Amounts above ₹5,000 stay with a person at any bar.
      </p>
      <form className="pick" method="get">
        <label>How sure
          <select name="bar" defaultValue={bar} key={bar}>
            {BARS.map((b) => <option key={b} value={b}>At least {b}% agreement</option>)}
          </select>
        </label>
        <label>Enough cases
          <select name="min" defaultValue={min} key={min}>
            {MINIMUMS.map((m) => <option key={m} value={m}>{m} or more</option>)}
          </select>
        </label>
        <button>Update plan</button>
      </form>
      {share === 0 ? next && (
        <p>Closest: <strong>{label(next.type)}, ₹ {next.band}</strong>, which needs {next.needed} more cases, all correct.</p>
      ) : (
        <div className="split" role="img" aria-label={`${percent(share)} of requests automatic, the rest with a person`}>
          <span style={{ width: percent(share) }} />
        </div>
      )}
      <dl className="figures">
        <div><dt>Automatic</dt><dd>{plan.automated_cases} of {plan.cases}</dd></div>
        <div><dt>With a person</dt><dd>{plan.cases - plan.automated_cases}</dd></div>
        <div><dt>Refund value handled</dt><dd>{rupees(plan.automated_paise)}</dd></div>
        <div><dt>Decided wrongly within it</dt><dd>{rupees(plan.wrong_paise)}</dd></div>
      </dl>
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th>Reason</th><th>Amount (₹)</th><th className="num">Cases</th><th className="num">Agreed</th>
              <th className="num">Low end</th><th className="num">Refund value</th><th>What happens</th>
            </tr>
          </thead>
          <tbody>
            {plan.rows.map((r) => (
              <tr key={r.type + r.band}>
                <td><Link href={`/runs/${run}/review?show=all&type=${r.type}`}>{label(r.type)}</Link></td>
                <td>{r.band}</td>
                <td className="num">{r.cases}</td>
                <td className="num">{r.agreed}</td>
                <td className="num">{percent(r.low)}</td>
                <td className="num">{rupees(r.paise)}</td>
                <td>
                  <span className={`verdict ${r.automate ? "automate" : r.always_person ? "human" : "suggest"}`}>
                    {r.automate ? "Switch on" : r.always_person ? "Always a person"
                      : r.needed === null ? "Not reachable with this agent"
                        : `Needs ${r.needed} more, all correct`}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="muted lead">
        Agreement is measured against the person who decided, unless a reviewer marked the agent as right. Reviewing
        disagreements can change this plan.
      </p>
    </>
  );
}
