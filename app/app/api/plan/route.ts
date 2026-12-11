import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import path from "node:path";

export const runtime = "nodejs";

// DOCTOR_PYTHON wins. Otherwise a .venv in app/ or the repo root, then python3.
function python() {
  if (process.env.DOCTOR_PYTHON) return process.env.DOCTOR_PYTHON;
  const found = [".venv", path.join("..", ".venv")]
    .flatMap((venv) => [path.join(venv, "bin", "python"), path.join(venv, "Scripts", "python.exe")])
    .map((file) => path.join(process.cwd(), file))
    .find(existsSync);
  return found ?? "python3";
}

// Runs one step of doctor_backend/plan_cli.py and passes its JSON lines through.
export async function POST(request: Request) {
  const step = new URL(request.url).searchParams.get("step");
  if (step !== "extract" && step !== "plan") {
    return Response.json({ error: "Unknown step." }, { status: 400 });
  }
  const body = await request.text();
  if (Buffer.byteLength(body) > 64_000) {
    return Response.json({ error: "The note is too long for this demo." }, { status: 413 });
  }

  const child = spawn(python(), [path.join(process.cwd(), "doctor_backend", "plan_cli.py"), step], {
    stdio: ["pipe", "pipe", "ignore"],
    timeout: 120_000,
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
        finish(code === 0 ? undefined : "The note could not be read.");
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
