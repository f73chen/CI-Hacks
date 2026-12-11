import { patientMode, runPatientBackend } from "../../../../lib/run-python";

export const runtime = "nodejs";

// Ticks cards from English speech before the patient sends, with a quick, capped match.
// The browser stops waiting after about 10 s and leaves the cards as they are.
export async function POST(request: Request) {
  const mode = patientMode(request);
  if (mode instanceof Response) return mode;
  const body = await request.text();
  if (Buffer.byteLength(body) > 16_000) {
    return Response.json({ error: "The message is too long." }, { status: 413 });
  }
  const result = await runPatientBackend(["match", mode], body, 15_000);
  return Response.json(result);
}
