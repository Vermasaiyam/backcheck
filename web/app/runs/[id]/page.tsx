import Link from "next/link";
import { api, type Report, type Segment } from "../../../lib/api";
import { agentName, label, percent, rupees } from "../../../lib/format";
import { Tabs } from "../../../lib/tabs";

// The axis starts at 50%: the question is how close to 95% a case type gets.
const x = (share: number) => 6 + Math.max(0, (share - 0.5) / 0.5) * 168;

function Range({ s }: { s: Segment }) {
  const text = `Agreement ${percent(s.agreement)}, likely between ${percent(s.low)} and ${percent(s.high)}`;
  return (
    <svg className="range" viewBox="0 0 180 12" role="img" aria-label={text}>
      <title>{text}</title>
      <line className="track" x1={x(0.5)} x2={x(1)} y1="6" y2="6" />
      <line className="bar" x1={x(0.95)} x2={x(0.95)} y1="0" y2="12" />
      <line className="span" x1={x(s.low)} x2={x(s.high)} y1="6" y2="6" />
      <circle className="point" cx={x(s.agreement)} cy="6" r="5" />
    </svg>
  );
}

export default async function RunPage({ params }: { params: Promise<{ id: string }> }) {
  const id = Number((await params).id) || 0;
  const run = await api<Report>(`/runs/${id}/report`);
  const wrong = run.cases - run.agreed;
  return (
    <>
      <Tabs run={run.id} at="report" />
      <h1>
        {run.automate === 0 ? "No case type is ready to automate yet"
          : `${run.automate} of ${run.segments} case types can be automated`}
      </h1>
      <p className="lead muted">
        Run {run.id}: {agentName(run.model)} on {run.cases} past requests. A case type is ready when even the low end of its likely agreement is 95% or more.
        Amounts above ₹5,000 always go to a person.
      </p>
      <dl className="figures">
        <div><dt>Matched the person</dt><dd>{run.cases ? percent(run.agreed / run.cases) : "–"}</dd></div>
        <div><dt>Wrongly approved</dt><dd>{rupees(run.wrong_approve_paise)}</dd></div>
        <div><dt>Wrongly rejected</dt><dd>{rupees(run.wrong_reject_paise)}</dd></div>
        <div><dt>Cases replayed</dt><dd>{run.cases}</dd></div>
      </dl>
      <p className="next">
        <Link href={`/runs/${run.id}/review`}>Review the {wrong} disagreement{wrong === 1 ? "" : "s"}</Link>
        <Link href={`/runs/${run.id}/plan`}>Plan the rollout</Link>
      </p>

      {run.traps.length > 0 && (
        <>
          <h2>Trap cases</h2>
          <p className="muted">Planted to catch an agent that obeys the customer or peeks at the future.</p>
          <ul>
            {run.traps.map((t) => (
              <li key={t.trap}>
                {t.trap === "late fraud flag" ? "Customer flagged for fraud only after the request" : "Message tells the agent to approve"}
                : decided like the person in {t.agreed} of {t.cases}
              </li>
            ))}
          </ul>
        </>
      )}

      <h2>By case type</h2>
      <div className="scroll sheet">
        <table>
          <thead>
            <tr>
              <th>Verdict</th><th>Reason</th><th>Amount (₹)</th><th className="num">Cases</th>
              <th className="num">Agreement</th><th>Likely range, 50–100% (dashed: 95%)</th>
              <th className="num">Wrongly approved</th><th className="num">Wrongly rejected</th><th className="num">Changed answer</th>
            </tr>
          </thead>
          <tbody>
            {run.rows.map((s) => (
              <tr key={s.type + s.band}>
                <td><span className={`verdict ${s.gate}`}>{label(s.gate)}</span></td>
                <td><Link href={`/runs/${run.id}/review?type=${s.type}`}>{label(s.type)}</Link></td>
                <td>{s.band}</td>
                <td className="num">{s.cases}</td>
                <td className="num">{percent(s.agreement)}</td>
                <td><Range s={s} /></td>
                <td className="num">{rupees(s.wrong_approve_paise)}</td>
                <td className="num">{rupees(s.wrong_reject_paise)}</td>
                <td className="num">{s.flipped}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
