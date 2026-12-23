// The browser cannot send the API token, so the download goes through the server.
export async function GET(_: Request, { params }: { params: Promise<{ id: string }> }) {
  const id = Number((await params).id) || 0;
  const token = process.env.BACKCHECK_TOKEN;
  const res = await fetch(`${process.env.BACKCHECK_API ?? "http://127.0.0.1:8000"}/api/runs/${id}/cases.csv`, {
    cache: "no-store",
    headers: token ? { authorization: `Bearer ${token}` } : {},
  });
  if (!res.ok) return new Response("Not found", { status: res.status });
  return new Response(await res.text(), {
    headers: {
      "content-type": "text/csv; charset=utf-8",
      "content-disposition": `attachment; filename="backcheck-run-${id}.csv"`,
    },
  });
}
