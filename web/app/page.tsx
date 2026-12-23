import Link from "next/link";
import { api, type Run } from "../lib/api";
import { day, percent, rupees } from "../lib/format";

export const dynamic = "force-dynamic";

export default async function Home() {
  const runs = await api<Run[]>("/runs");
  return (
    <>
      <h1>Runs</h1>
      <p className="lead muted">Each run replays past refund requests and compares the agent with the person who decided.</p>
      {runs.length === 0 ? (
        <p>Nothing yet. Run <code>backcheck replay</code> to make the first one.</p>
      ) : (
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>Run</th><th>Agent</th><th>Date</th><th className="num">Cases</th><th className="num">Agreement</th>
                <th className="num">Money decided wrongly</th><th className="num">Case types safe to automate</th>
              </tr>
            </thead>
            <tbody>
              {runs.map((r) => (
                <tr key={r.id}>
                  <td><Link href={`/runs/${r.id}`}>Run {r.id}</Link></td>
                  <td>{r.model}</td>
                  <td>{day(r.created_at)}</td>
                  <td className="num">{r.cases}</td>
                  <td className="num">{r.cases ? percent(r.agreed / r.cases) : "–"}</td>
                  <td className="num">{rupees(r.wrong_approve_paise + r.wrong_reject_paise)}</td>
                  <td className="num">{r.automate} of {r.segments}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
