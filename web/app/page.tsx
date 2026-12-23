import Link from "next/link";
import { api, type Run } from "../lib/api";

export const dynamic = "force-dynamic";

export default async function Home() {
  const runs = await api<Run[]>("/runs");
  return (
    <>
      <h1>BackCheck</h1>
      {runs.length === 0 ? (
        <p>No runs yet. Run <code>backcheck replay</code> first.</p>
      ) : (
        <ul>
          {runs.map((r) => (
            <li key={r.id}>
              <Link href={`/runs/${r.id}`}>Run {r.id}</Link>: {r.model}, {r.created_at}
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
