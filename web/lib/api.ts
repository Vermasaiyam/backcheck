const BASE = process.env.BACKCHECK_API ?? "http://127.0.0.1:8000";

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = process.env.BACKCHECK_TOKEN;
  const res = await fetch(`${BASE}/api${path}`, {
    ...init,
    cache: "no-store",
    headers: { ...init.headers, ...(token && { authorization: `Bearer ${token}` }) },
  });
  if (res.status === 404) (await import("next/navigation")).notFound();
  if (!res.ok) throw new Error(`API ${res.status} for ${path}`);
  return res.json() as Promise<T>;
}

export type Run = {
  id: number; agent: string; model: string; created_at: string; cases: number; agreed: number;
  wrong_approve_paise: number; wrong_reject_paise: number; automate: number; segments: number;
};

export type Segment = {
  type: string; band: string; cases: number; agreement: number; low: number; high: number;
  wrong_approve_paise: number; wrong_reject_paise: number; flipped: number;
  gate: "automate" | "suggest" | "human";
};

export type Trap = { trap: string; cases: number; agreed: number };

export type Report = Run & { rows: Segment[]; traps: Trap[]; cost_usd: number | null };

export type Event = { ts: string; kind: string; [key: string]: unknown };

type Queued = {
  id: string; type: string; amount_paise: number; human: string; agent: string;
  review: "human" | "agent" | null; agreed: boolean;
};

export type Selected = Queued & {
  reason: string; lookups: string[]; message: string; has_photo: boolean; opened_at: string;
  policy: { version: string; rules: string[] }; order: Event[]; history: Event[];
};

export type Comparison = {
  cases: number;
  a: Side; b: Side;
  differ: { id: string; type: string; amount_paise: number; human: string; a: string; b: string; b_reason: string }[];
};

type Side = {
  run_id: number; model: string; agreed: number; wrong_approve_paise: number;
  wrong_reject_paise: number; escalated: number; tokens: number; seconds: number;
  traps: Trap[]; cost_usd: number | null;
};

export type PlanRow = {
  type: string; band: string; cases: number; agreed: number; low: number; automate: boolean;
  always_person: boolean; needed: number | null; paise: number; wrong_paise: number;
};

export type Plan = {
  cases: number; automated_cases: number; automated_paise: number; wrong_paise: number; rows: PlanRow[];
};

export type Queue = { queue: Queued[]; selected: Selected | null };
