import { patientMode, runPatientBackend } from "../../../../lib/run-python";

export const runtime = "nodejs";

// Turns a short English recording (16 kHz mono WAV from the browser) into text.
export async function POST(request: Request) {
  const mode = patientMode(request);
  if (mode instanceof Response) return mode;
  if (Number(request.headers.get("content-length") ?? 0) > 2_000_000) {
    return Response.json({ error: "The recording is too long. Keep it under 30 seconds." }, { status: 413 });
  }
  const audio = Buffer.from(await request.arrayBuffer());
  if (audio.byteLength > 2_000_000) {
    return Response.json({ error: "The recording is too long. Keep it under 30 seconds." }, { status: 413 });
  }
  const result = await runPatientBackend(["transcribe", mode], audio, 45_000);
  return Response.json(result);
}
