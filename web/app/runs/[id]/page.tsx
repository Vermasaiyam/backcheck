import Link from "next/link";
import { notFound } from "next/navigation";
import { revalidatePath } from "next/cache";
import { api, rupees, type Disagreement, type Report } from "../../../lib/api";

async function saveReview(runId: number, caseId: string, form: FormData) {
  "use server";
  await api(`/runs/${runId}/reviews`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ case_id: caseId, right_side: form.get("right_side") }),
  });
  revalidatePath(`/runs/${runId}`);
}

export default async function RunPage({ params }: { params: Promise<{ id: string }> }) {
  const id = Number((await params).id);
  if (!Number.isInteger(id)) notFound();
  const [report, wrong] = await Promise.all([
    api<Report>(`/runs/${id}/report`),
    api<{ total: number; items: Disagreement[] }>(`/runs/${id}/disagreements`),
  ]);
  return (
    <>
      <p><Link href="/">All runs</Link></p>
      <h1>Run {id}</h1>
      <p>Agreed on {report.agreed} of {report.cases} cases.</p>
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th>Type</th><th>Amount</th><th>Cases</th><th>Agreement</th><th>95% range</th>
              <th>Wrong approvals</th><th>Wrong rejections</th><th>Changed answer</th><th>Verdict</th>
            </tr>
          </thead>
          <tbody>
            {report.segments.map((s) => (
              <tr key={s.type + s.band}>
                <td>{s.type.replace("_", " ")}</td>
                <td>{s.band}</td>
                <td>{s.cases}</td>
                <td>{Math.round(s.agreement * 100)}%</td>
                <td>{Math.round(s.low * 100)}–{Math.round(s.high * 100)}%</td>
                <td>{rupees(s.wrong_approve_paise)}</td>
                <td>{rupees(s.wrong_reject_paise)}</td>
                <td>{s.flipped}</td>
                <td>{s.gate}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <h2>Disagreements ({wrong.total})</h2>
      {wrong.total > wrong.items.length && <p>Showing the {wrong.items.length} largest amounts.</p>}
      {wrong.items.map((c) => (
        <article key={c.id}>
          <h3>{c.id}: {c.type.replace("_", " ")}, {rupees(c.amount_paise)}</h3>
          <p>Human: <b>{c.human}</b>. Agent: <b>{c.agent}</b> ({c.reason})</p>
          <p>Customer wrote: {c.message}</p>
          <details>
            <summary>What was known on {c.opened_at.slice(0, 10)}</summary>
            <pre>{JSON.stringify({ policy: c.policy, photo: c.has_photo, order: c.order, history: c.history }, null, 2)}</pre>
          </details>
          <form action={saveReview.bind(null, id, c.id)}>
            <p>Who was right?</p>
            <button name="right_side" value="human" aria-pressed={c.review === "human"}>Human</button>
            <button name="right_side" value="agent" aria-pressed={c.review === "agent"}>Agent</button>
          </form>
        </article>
      ))}
    </>
  );
}
