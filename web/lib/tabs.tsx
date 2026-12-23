import Link from "next/link";

const TABS = [
  ["report", "Report", ""],
  ["review", "Disagreements", "/review"],
  ["all", "All cases", "/review?show=all"],
  ["plan", "Rollout plan", "/plan"],
] as const;

export function Tabs({ run, at }: { run: number; at: (typeof TABS)[number][0] }) {
  return (
    <div className="tabs">
      <nav aria-label={`Run ${run}`}>
        {TABS.map(([key, text, path]) => (
          <Link key={key} href={`/runs/${run}${path}`} aria-current={at === key ? "page" : undefined}>{text}</Link>
        ))}
      </nav>
      {/* A download, not a page: a plain link, so the router does not prefetch it. */}
      <a href={`/runs/${run}/export`} download>Download CSV</a>
    </div>
  );
}
