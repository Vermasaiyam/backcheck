import Link from "next/link";
import "./globals.css";

export const metadata = { title: "BackCheck", description: "Test an agent on past cases before it acts" };
export const viewport = { width: "device-width", initialScale: 1 };

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <header className="top">
          <div>
            <Link href="/" className="brand">
              <svg viewBox="0 0 20 20" aria-hidden="true">
                <path d="M10 2a8 8 0 1 1-7.4 5" /><path d="M2 2v5h5" /><path d="m6.5 10.5 2.5 2.5 4.5-5" />
              </svg>
              BackCheck
            </Link>
            <nav aria-label="Main">
              <Link href="/">Overview</Link>
              <Link href="/#runs">Runs</Link>
              <Link href="/compare">Compare</Link>
              <a href="https://github.com/Vermasaiyam/backcheck">GitHub</a>
            </nav>
          </div>
        </header>
        <main>{children}</main>
        <footer>Refund approvals, tested on synthetic data. No real customer is involved.</footer>
      </body>
    </html>
  );
}
