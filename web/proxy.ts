import { NextResponse, type NextRequest } from "next/server";
import { createHash, timingSafeEqual } from "node:crypto";

const digest = (value: string) => createHash("sha256").update(value).digest();

// Set BACKCHECK_PASSWORD to require a login (any user name). Covers pages and server actions.
export function proxy(request: NextRequest) {
  const password = process.env.BACKCHECK_PASSWORD;
  if (!password) return NextResponse.next();
  const [scheme, encoded] = (request.headers.get("authorization") ?? "").split(" ");
  if (scheme === "Basic" && encoded) {
    const sent = Buffer.from(encoded, "base64").toString().split(":").slice(1).join(":");
    if (timingSafeEqual(digest(sent), digest(password))) return NextResponse.next();
  }
  return new NextResponse("Login required", {
    status: 401,
    headers: { "www-authenticate": 'Basic realm="BackCheck"' },
  });
}
