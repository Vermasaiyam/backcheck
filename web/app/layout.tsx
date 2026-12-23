import Link from "next/link";
import "./globals.css";

export const metadata = { title: "BackCheck", description: "Test an agent on past cases before it acts" };
export const viewport = { width: "device-width", initialScale: 1 };

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <header>
          <Link href="/" className="brand">BackCheck</Link>
          <nav>
            <Link href="/">Runs</Link>
            <Link href="/compare">Compare</Link>
          </nav>
          <span className="muted">Refund approvals · synthetic data</span>
        </header>
        <main>{children}</main>
      </body>
    </html>
  );
}
