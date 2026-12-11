export const runtime = "nodejs";

// The nurse view's one connection to the plan store (glycoguard-issue-pack/server.py). The browser
// talks to this route, and this route talks to the server, so no CORS and no second store.
const server = () => (process.env.PLAN_SERVER_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");

async function relay(path: string, init?: RequestInit) {
  try {
    const response = await fetch(`${server()}${path}`, { ...init, cache: "no-store", signal: AbortSignal.timeout(4000) });
    const data: unknown = await response.json().catch(() => ({ error: "The plan server sent no JSON." }));
    return Response.json(data, { status: response.status });
  } catch {
    return Response.json(
      { error: `The plan server is not reachable at ${server()}. Start it from the repo root: cd glycoguard-issue-pack && python3 server.py` },
      { status: 503 }
    );
  }
}

export async function GET() {
  return relay("/api/plans");
}

// ?to=event posts one event; ?to=state patches the demo clock (demo tool only).
export async function POST(request: Request) {
  const to = new URL(request.url).searchParams.get("to");
  if (to !== "event" && to !== "state") {
    return Response.json({ error: "Unknown target." }, { status: 400 });
  }
  const body = await request.text();
  if (Buffer.byteLength(body) > 16_000) {
    return Response.json({ error: "The event is too large." }, { status: 413 });
  }
  return relay(`/api/${to}`, { method: "POST", headers: { "Content-Type": "application/json" }, body });
}
