// "Reset demo" on the admin page also clears the plan server (glycoguard-issue-pack/server.py), where the
// doctor's signed plan and the nurse events live. The patch is the same fresh state the doctor screen's
// own reset sends (mockup/app.js fresh()), minus what only one screen keeps.
const FRESH = {
  step: "note", extract: null, risk: null, meds: null, answers: {}, picked: {}, doses: {},
  extraChecks: true, protocolOn: true, noteText: null, signedAt: null, draft: false,
  events: [], review: null, clock: "19:40", night: false, nurses: 2
};

export function resetPlanServer(): void {
  void fetch("/api/ward?to=state", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ patch: FRESH })
  }).catch(() => undefined);   // the plan server may be off; the browser's own case still resets
}
