import { patientMode, runPatientBackend } from "../../../../lib/run-python";

export const runtime = "nodejs";

// Translates and matches the words in one patient report. The browser has already saved the report,
// so this only adds to it.
export async function POST(request: Request) {
  const mode = patientMode(request);
  if (mode instanceof Response) return mode;
  const body = await request.text();
  if (Buffer.byteLength(body) > 16_000) {
    return Response.json({ error: "The message is too long." }, { status: 413 });
  }
  const result = await runPatientBackend(["process", mode], body, 90_000);
  return Response.json(result);
}
