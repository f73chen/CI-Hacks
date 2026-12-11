import { spawn } from "node:child_process";
import path from "node:path";

export const runtime = "nodejs";

export async function POST(request: Request) {
  // The browser can opt into offline demo. The server alone enables live calls.
  const mode = new URL(request.url).searchParams.get("mode");
  if (mode !== "demo" && mode !== "live") {
    return Response.json({ error: "Choose offline demo or live analysis." }, { status: 400 });
  }
  if (mode === "live" && process.env.DOCTOR_LIVE_ENABLED !== "1") {
    return Response.json({ error: "Live analysis is disabled on this server. Choose Offline demo." }, { status: 503 });
  }

  const body = await request.text();
  if (Buffer.byteLength(body) > 64_000) {
    return Response.json({ error: "Intake exceeds the demo size limit." }, { status: 413 });
  }

  const child = spawn(process.env.DOCTOR_PYTHON || "python3", [
    path.join(process.cwd(), "doctor_backend", "workflow.py"), mode
  ], {
    stdio: ["pipe", "pipe", "ignore"],
    timeout: 200_000,
    env: { ...process.env, PYTHONOPTIMIZE: "", PYTHONDONTWRITEBYTECODE: "1" }
  });
  const encoder = new TextEncoder();
  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      let closed = false;
      function finish(error?: string) {
        if (closed) return;
        closed = true;
        if (error) controller.enqueue(encoder.encode("\n" + JSON.stringify({ error }) + "\n"));
        controller.close();
      }

      child.stdout.on("data", (chunk: Buffer) => { if (!closed) controller.enqueue(chunk); });
      child.once("error", () => finish("Local Python is unavailable. Check DOCTOR_PYTHON."));
      child.once("close", (code) => {
        request.signal.removeEventListener("abort", abort);
        finish(code === 0 ? undefined : "Doctor workflow stopped before completion.");
      });
      child.stdin.on("error", () => { /* The process exit provides the safe error. */ });
      function abort() { child.kill(); }
      request.signal.addEventListener("abort", abort, { once: true });
      if (request.signal.aborted) abort();
      child.stdin.end(body);
    },
    cancel() { child.kill(); }
  });
  return new Response(stream, { headers: { "Content-Type": "application/x-ndjson; charset=utf-8", "Cache-Control": "no-store" } });
}
