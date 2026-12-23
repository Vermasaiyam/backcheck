import Link from "next/link";

// A row of choices where one is on. Each choice is a link, so it works without client code.
export function Choices({ title, items }: {
  title: string; items: { href: string; text: string; on: boolean }[];
}) {
  return (
    <div className="choices">
      <span className="choices-title">{title}</span>
      <div role="group" aria-label={title}>
        {items.map((i) => (
          <Link key={i.href} href={i.href} scroll={false} aria-current={i.on ? "true" : undefined}>{i.text}</Link>
        ))}
      </div>
    </div>
  );
}
