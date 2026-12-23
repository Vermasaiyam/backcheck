import Link from "next/link";
import { redirect } from "next/navigation";
import { api, type Event, type Queue, type Selected } from "../../../../lib/api";
import { day, label, rupees } from "../../../../lib/format";
import { Tabs } from "../../../../lib/tabs";

type Props = {
  params: Promise<{ id: string }>;
  searchParams: Promise<{ type?: string; case?: string; show?: string }>;
};

const href = (run: number, all: boolean, type?: string, caseId?: string) => {
  const query = new URLSearchParams(
    { ...(all && { show: "all" }), ...(type && { type }), ...(caseId && { case: caseId }) }).toString();
  return `/runs/${run}/review${query && `?${query}`}`;
};

async function save(run: number, caseId: string, next: string, form: FormData) {
  "use server";
  await api(`/runs/${run}/reviews`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ case_id: caseId, right_side: form.get("right_side") }),
  });
  redirect(next);
}

function describe(e: Event) {
  if (e.kind === "placed") return `Order placed, ${rupees(e.amount_paise as number)}`;
  if (e.kind === "delivered") return `Delivered, ${e.confirmed_by_otp ? "confirmed by OTP" : "no OTP confirmation"}`;
  if (e.kind === "refund") return "Earlier refund";
  if (e.kind === "fraud_flag") return "Customer flagged for fraud";
  return label(e.kind);
}

function Case({ run, c, next }: { run: number; c: Selected; next: string }) {
  const events = [...c.order, ...c.history].sort((a, b) => a.ts.localeCompare(b.ts));
  return (
    <section className="sheet case" aria-label={`Case ${c.id}`}>
      <h2>{label(c.type)}, {rupees(c.amount_paise)}</h2>
      <p className="muted">Case {c.id}, requested {day(c.opened_at)}</p>
      <div className={`versus ${c.human === c.agent ? "same" : "differ"}`}>
        <div>Person decided<strong>{label(c.human)}</strong></div>
        <div>Agent proposed<strong>{label(c.agent)}</strong><span className="muted">{c.reason}</span></div>
      </div>
      <h3>Customer wrote</h3>
      <blockquote>{c.message}</blockquote>
      <p className="muted">{c.has_photo ? "A photo was attached." : "No photo was attached."}</p>
      <h3>What was known that day</h3>
      <ol className="timeline">
        {events.map((e, i) => (
          <li key={i}><span className="muted">{day(e.ts)}</span>{describe(e)}</li>
        ))}
        <li className="now"><span>{day(c.opened_at)}</span>Refund requested. Nothing after this is shown to the agent.</li>
      </ol>
      <h3>What the agent looked up</h3>
      <p>{c.lookups.length ? c.lookups.map((l) => label(l.replace("get_", ""))).join(", ") : "Nothing"}</p>
      <h3>Policy in force ({c.policy.version})</h3>
      <ul>{c.policy.rules.map((rule) => <li key={rule}>{rule}</li>)}</ul>
      {(c.human !== c.agent || c.review) && <form className="answer" action={save.bind(null, run, c.id, next)}>
        <span>Who was right?</span>
        <button name="right_side" value="human" aria-pressed={c.review === "human"}>The person</button>
        <button name="right_side" value="agent" aria-pressed={c.review === "agent"}>The agent</button>
      </form>}
    </section>
  );
}

export default async function Review({ params, searchParams }: Props) {
  const run = Number((await params).id) || 0;
  const { type, case: caseId, show } = await searchParams;
  const all = show === "all";
  const query = new URLSearchParams(
    { ...(all && { show: "all" }), ...(type && { type }), ...(caseId && { case: caseId }) });
  const { queue, selected } = await api<Queue>(`/runs/${run}/disagreements?${query}`);
  const done = queue.filter((c) => c.review).length;
  const wrong = queue.filter((c) => c.review || !c.agreed).length;
  const at = queue.findIndex((c) => c.id === selected?.id);
  const next = [...queue.slice(at + 1), ...queue.slice(0, at)].find((c) => !c.review && !c.agreed);
  const types = ["changed_mind", "damaged", "not_delivered", "wrong_item"];
  return (
    <>
      <Tabs run={run} at={all ? "all" : "review"} />
      <h1>{all ? "Every decision" : "Where they disagreed"}</h1>
      <p className="muted lead">
        {all ? "Open any request to see what the agent knew, what it looked up and what it proposed."
          : "Read the case as it stood that day and record who was right."}
      </p>
      <p className="muted">
        {all ? `${queue.length} cases in case order` : `${done} of ${wrong} reviewed, largest amounts first`}
      </p>
      <nav className="filters" aria-label="Filter by reason">
        <Link href={href(run, all)} aria-current={!type ? "page" : undefined}>All</Link>
        {types.map((t) => (
          <Link key={t} href={href(run, all, t)} aria-current={type === t ? "page" : undefined}>{label(t)}</Link>
        ))}
      </nav>
      {!selected ? (
        <p>{all ? "No cases here." : "No disagreements here. The agent and the person agreed on every case."}</p>
      ) : (
        <div className="review">
          <ul className="queue">
            {queue.map((c) => (
              <li key={c.id}>
                <Link href={href(run, all, type, c.id)} scroll={false} aria-current={c.id === selected.id ? "true" : undefined}>
                  <span>{label(c.type)}</span>
                  <span>{rupees(c.amount_paise)}</span>
                  <span className="muted">{c.id}</span>
                  <span className="muted">{c.review ? `${c.review === "agent" ? "Agent" : "Person"} was right` : c.agreed ? "Agreed" : "Open"}</span>
                </Link>
              </li>
            ))}
          </ul>
          <Case run={run} c={selected} next={href(run, all, type, next?.id ?? selected.id)} />
        </div>
      )}
    </>
  );
}
