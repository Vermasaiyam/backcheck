import Link from "next/link";
import { api, type Run } from "../lib/api";
import { agentName, day, percent, rupees } from "../lib/format";

export const dynamic = "force-dynamic";

const STEPS = [
  ["Rebuild the day", "Each past refund request is shown as it looked when it arrived. Anything that happened later is hidden."],
  ["Let the agent decide", "It reads the policy, the order and the customer's history, then proposes approve, reject or hand over. Nothing is executed."],
  ["Score and gate", "Its answers are set against what a person decided. Only the kinds of request that pass your bar could be switched on."],
];

export default async function Home() {
  const runs = await api<Run[]>("/runs");
  // The biggest test says the most; among equals, the newest (the list is newest first).
  const main = [...runs].sort((a, b) => b.cases - a.cases)[0];
  return (
    <>
      <section className="hero">
        <div>
          <h1>Test an AI agent on last month&apos;s refunds before it touches this month&apos;s</h1>
          <p>
            BackCheck replays past requests through an agent and shows where it would have been wrong, how much money
            that would have cost, and which requests it is safe to hand over.
          </p>
          {main && (
            <p className="actions">
              <Link className="button primary" href={`/runs/${main.id}`}>Open the main report</Link>
              <Link className="button" href={`/runs/${main.id}/plan`}>See what could be automated</Link>
            </p>
          )}
        </div>
        <figure className="freeze">
          <figcaption>One replayed request</figcaption>
          <ol>
            <li><span>9 Aug</span>Order placed, ₹13,134</li>
            <li><span>12 Aug</span>Delivered</li>
            <li className="asked"><span>13 Aug</span>Customer asks for a refund</li>
            <li className="cut">The agent sees nothing below this line</li>
            <li className="hidden"><span>2 Sep</span>Customer flagged for fraud</li>
          </ol>
        </figure>
      </section>

      <section className="steps" aria-label="How it works">
        {STEPS.map(([title, text], i) => (
          <div key={title}>
            <b>{i + 1}</b>
            <h2>{title}</h2>
            <p>{text}</p>
          </div>
        ))}
      </section>

      <section className="sheet" id="runs">
        <div className="sheet-head">
          <h2>Test runs</h2>
          <p>Each run is one agent answering one set of past requests.</p>
        </div>
        {runs.length === 0 ? (
          <p>Nothing yet. Run <code>backcheck replay</code> to make the first one.</p>
        ) : (
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  <th>Run</th><th>Agent</th><th className="wide">Date</th><th className="num">Cases</th><th>Matched the person</th>
                  <th className="num">Money decided wrongly</th><th className="num">Request types ready</th>
                </tr>
              </thead>
              <tbody>
                {runs.map((r) => (
                  <tr key={r.id}>
                    <td><Link href={`/runs/${r.id}`}>Run {r.id}</Link></td>
                    <td>{agentName(r.model)}</td>
                    <td className="muted wide">{day(r.created_at)}</td>
                    <td className="num">{r.cases}</td>
                    <td>
                      {r.cases ? (
                        <span className="meter">
                          <i aria-hidden="true"><i style={{ width: percent(r.agreed / r.cases) }} /></i>
                          {percent(r.agreed / r.cases)}
                        </span>
                      ) : "–"}
                    </td>
                    <td className="num">{rupees(r.wrong_approve_paise + r.wrong_reject_paise)}</td>
                    <td className="num">{r.automate} of {r.segments}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}
