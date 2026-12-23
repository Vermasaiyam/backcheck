const BASE = process.env.BACKCHECK_API ?? "http://127.0.0.1:8000";

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}/api${path}`, { cache: "no-store", ...init });
  if (!res.ok) throw new Error(`API ${res.status} for ${path}`);
  return res.json() as Promise<T>;
}

export type Run = { id: number; agent: string; model: string; created_at: string };

export type Segment = {
  type: string; band: string; cases: number; agreement: number; low: number; high: number;
  wrong_approve_paise: number; wrong_reject_paise: number; flipped: number; gate: string;
};

export type Report = { cases: number; agreed: number; segments: Segment[] };

type Event = { ts: string; kind: string; [key: string]: unknown };

export type Disagreement = {
  id: string; type: string; amount_paise: number; human: string; agent: string; reason: string;
  review: "human" | "agent" | null; message: string; has_photo: boolean; opened_at: string;
  policy: string; order: Event[]; history: Event[];
};

export const rupees = (paise: number) => `₹${(paise / 100).toLocaleString("en-IN")}`;
