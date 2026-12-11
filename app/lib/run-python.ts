import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import path from "node:path";

// PATIENT_PYTHON wins, then DOCTOR_PYTHON. Otherwise a .venv in app/ or the repo root, as the plan route
// does, so the hosted container (which installs the packages in /srv/.venv) needs no setting. Then python3.
function python() {
  const set = process.env.PATIENT_PYTHON || process.env.DOCTOR_PYTHON;
  if (set) return set;
  const found = [".venv", path.join("..", ".venv")]
    .flatMap((venv) => [path.join(venv, "bin", "python"), path.join(venv, "Scripts", "python.exe")])
    .map((file) => path.join(process.cwd(), file))
    .find(existsSync);
  return found ?? "python3";
}

// Runs one patient_backend command, sends `input` on stdin, and returns its single JSON reply.
// Python stderr is ignored, since tracebacks can hold request data.
export function runPatientBackend(args: string[], input: Buffer | string, timeout: number): Promise<unknown> {
  return new Promise((resolve) => {
    const child = spawn(python(), [path.join(process.cwd(), "patient_backend", "workflow.py"), ...args], {
      stdio: ["pipe", "pipe", "ignore"],
      timeout,
      env: { ...process.env, PYTHONDONTWRITEBYTECODE: "1" }
    });
    let output = "";
    let settled = false;
    const finish = (value: unknown) => {
      if (!settled) {
        settled = true;
        resolve(value);
      }
    };
    child.stdout.setEncoding("utf8");
    child.stdout.on("data", (chunk: string) => { output += chunk; });
    child.once("error", () => finish({ error: "Local Python is unavailable. Set PATIENT_PYTHON or DOCTOR_PYTHON." }));
    child.once("close", () => {
      try {
        finish(JSON.parse(output));
      } catch {
        finish({ error: "The patient AI step stopped before it finished." });
      }
    });
    child.stdin.on("error", () => undefined);
    child.stdin.end(input);
  });
}

export function patientMode(request: Request): "demo" | "live" | Response {
  const mode = new URL(request.url).searchParams.get("mode");
  if (mode !== "demo" && mode !== "live") {
    return Response.json({ error: "Choose offline demo or live." }, { status: 400 });
  }
  if (mode === "live" && process.env.PATIENT_LIVE_ENABLED !== "1") {
    return Response.json({ error: "Live patient AI is off on this server. Choose Offline demo in Admin." }, { status: 503 });
  }
  return mode;
}
