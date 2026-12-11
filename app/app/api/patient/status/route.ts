export const runtime = "nodejs";
export const dynamic = "force-dynamic";

// Tells the browser whether live patient AI is on, so a deploy with PATIENT_LIVE_ENABLED=1 and a Cohere key
// (the hosted demo) starts the patient view in live mode instead of offline demo.
export function GET() {
  return Response.json({ live: process.env.PATIENT_LIVE_ENABLED === "1" && Boolean(process.env.CO_API_KEY) });
}
