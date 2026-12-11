"""recommend(): an AI suggestion for each home diabetes medicine, from retrieved guideline passages.

For each medicine the guideline search finds the passages that bear on it (its Table 2 cell at her
kidney level, and what the chapters say about it in hospital). One language-model call then reads
those passages and the facts from her note, and answers for every medicine: hold, reduce or
continue, one sentence why, and which passages support it.

Code checks the answer before anything is shown:
  * a suggestion must cite at least one of the passages that were retrieved for that medicine;
    with none, the medicine shows "No guideline support found" and nothing is preselected
  * a dose is kept only if that number is written in a cited passage, and never for an insulin
  * Hold is never accepted for an insulin (Chapter 16: basal insulin is not withheld)
  * only hold, reduce or continue; a new drug is never suggested
The doctor sees the cited passages, can change every choice, and signs.

The model is Groq while GROQ_API_KEY is set (temporary), else Cohere chat. Only the facts read
from the organizers' synthetic note or made-up text are sent, never anything from HDN.
"""
import hashlib
import json
import os
import re
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "recommend_cache.json")
PER_SITUATION = 3
CLASS_WORDS = {"metformin": "metformin biguanide", "sglt2": "SGLT2 inhibitor", "dpp4": "DPP4 inhibitor",
               "sulfonylurea": "sulfonylurea secretagogue hypoglycemia", "meglitinide": "meglitinide secretagogue hypoglycemia",
               "glp1": "GLP1 receptor agonist", "tzd": "thiazolidinedione", "acarbose": "acarbose"}
SYSTEM = """You help a hospital doctor decide what to do with a patient's home diabetes medicines at admission. \
The aim is to avoid hypoglycemia. Use ONLY the numbered guideline passages given for each medicine and the patient facts. \
For each medicine choose one action: "hold", "reduce" or "continue". If its passages do not support a choice, use null. \
Never suggest starting a drug. Never choose "hold" for an insulin. \
"cites" lists the ids of the passages that support your choice; a choice with no supporting passage must be null. \
"new_dose_mg_per_day" is a number only when the action is "reduce" AND a cited passage states that number as the most allowed \
AND the patient's daily dose is above it; otherwise null. It is always null for an insulin. \
"reason" is one plain sentence of at most 25 words, using only what the cited passages and the patient facts say. \
Where passages point in different directions, choose the more cautious action for hypoglycemia and kidney safety and say so. \
Answer with JSON only: {"medicines": [{"key": "...", "action": "hold|reduce|continue|null", "new_dose_mg_per_day": null, \
"reason": "...", "cites": ["id"]}]}"""


def _is_insulin(med):
    return str(med["cls"]).startswith("insulin")


def _source(chunk):
    chapter = (re.search(r"Chapter (\d+)", chunk["title"]) or [None, "?"])[1]
    part = re.match(r"(Table \d+|Figure \d+)", chunk["section"])
    return f"Ch {chapter}" + (f", {part[1]}" if part else "")


def queries(med, facts, band):
    """The searches run for one medicine: its kidney rule, then how it is handled in hospital."""
    if _is_insulin(med):
        return [f"Insulins at eGFR {band} maximum daily dose kidney function dose reduction",
                "basal insulin in hospital should not be withheld bolus insulin reduced not eating regularly hypoglycemia"]
    name = med["key"].replace("_", " ")
    situation = f"{name} {CLASS_WORDS.get(med['cls'], '')} noninsulin antihyperglycemic agents in hospital contraindications " \
                "irregular eating acute or chronic renal failure"
    if med["cls"] == "sglt2":
        situation = f"{name} SGLT2 inhibitors held fasting volume depletion" + (" heart failure agent to use" if facts.get("heart_failure") else "")
    return [f"{name} at eGFR {band} maximum daily dose kidney function", situation]


def retrieve(med, facts, band, search):
    """The passages for one medicine, without repeats: its own row of Table 2 at her kidney level
    (searched among that drug's rows only), then what the chapters, Table 1 and Figure 1 say about
    it (searched everywhere else)."""
    table_query, situation = queries(med, facts, band)
    drug = "insulin" if _is_insulin(med) else med["key"]
    found = {}
    if band:
        for hit in search(table_query, 1, lambda chunk: chunk.get("drug") == drug):
            found.setdefault(hit["id"], hit)
    for hit in search(situation, PER_SITUATION, lambda chunk: not chunk.get("drug")):
        found.setdefault(hit["id"], hit)
    return list(found.values())


def _prompt(home_meds, facts, passages):
    told = {k: facts.get(k) for k in ("egfr", "aki", "eating_less", "acutely_ill", "heart_failure", "admission_glucose", "diabetes_type")}
    lines = [q.split(" · ")[0] for q in ((facts.get("to_confirm") or [{}])[0].get("note_quotes") or [])]
    parts = ["Patient facts read from the admission note: " + json.dumps(told),
             "Lines quoted from the note: " + (" | ".join(lines) or "none")]
    for med in home_meds:
        parts.append(f"\nMedicine key={med['key']}: {med['drug']} ({med['cls']}), home dose {med.get('home_dose')}"
                     + (f", {med['daily_mg']} mg a day in total" if med.get("daily_mg") is not None else "") + ". Passages:")
        parts += [f"[{p['id']}] ({_source(p)}, {p['section']}) {' '.join(p['text'].split())[:600]}" for p in passages[med["key"]]] or ["(none found)"]
    return "\n".join(parts)


def ask_model(system, user, timeout=40):
    """One JSON answer from the language model. Returns (answer dict, model name)."""
    key = (os.getenv("GROQ_API_KEY") or "").strip()
    if key:
        model = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
        body = {"model": model, "response_format": {"type": "json_object"}, "temperature": 0,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        request = urllib.request.Request(
            os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1") + "/chat/completions", data=json.dumps(body).encode(),
            method="POST", headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json", "User-Agent": "glycoguard-demo"})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(json.load(response)["choices"][0]["message"]["content"]), model
    if not (os.getenv("CO_API_KEY") or "").strip():
        raise RuntimeError("no language model key is set (CO_API_KEY, or GROQ_API_KEY for now)")
    import cohere
    model = os.getenv("COHERE_CHAT_MODEL", "command-a-plus-05-2026")
    co = cohere.ClientV2(api_key=os.environ["CO_API_KEY"].strip(), timeout=timeout, max_retries=0)
    answer = co.chat(model=model, response_format={"type": "json_object"},
                     messages=[{"role": "system", "content": system}, {"role": "user", "content": user}])
    if answer.finish_reason != "COMPLETE":
        raise RuntimeError(f"the model stopped early: {answer.finish_reason}")
    return json.loads("".join(c.text for c in answer.message.content if c.type == "text")), model


def _number(value):
    return str(int(value)) if float(value).is_integer() else f"{float(value):g}"


def apply(base, answer, passages):
    """Checks the model's answer against the retrieved passages and writes it onto the rule-shaped list."""
    said = {str(item.get("key")): item for item in (answer.get("medicines") or []) if isinstance(item, dict)}
    out = []
    for med in base:
        item, mine = said.get(med["key"], {}), {p["id"]: p for p in passages[med["key"]]}
        insulin = _is_insulin(med)
        action = item.get("action") if item.get("action") in ("hold", "reduce", "continue") else None
        cited = [mine[c] for c in dict.fromkeys(item.get("cites") or []) if c in mine]
        if insulin and action == "hold":
            action = None                                    # never accepted, whatever the model says
        new = {**med, "by": "ai", "rule_action": med.get("action"), "why": None, "dose_default": None, "dose_limit": None, "caution": None}
        if not action or not cited:                          # no citation, no suggestion
            new.update(action=None, status="doctor_choice", passages=[],
                       status_text="No guideline support found for a suggestion. Your choice.")
            out.append(new)
            continue
        dose = item.get("new_dose_mg_per_day")
        if action == "reduce" and not insulin and isinstance(dose, (int, float)) and not isinstance(dose, bool) and dose > 0:
            written = re.compile(r"(?<![\d.,])" + re.escape(_number(dose)) + r"(?![\d.,]*\d)")
            if any(written.search(p["text"].replace(",", "")) for p in cited):
                new["dose_default"], new["dose_limit"] = _number(dose), f"at most {_number(dose)} mg a day"
        reason = " ".join(str(item.get("reason") or "").split())[:240]
        new.update(action=action, status="suggested", why=reason or None,
                   status_text=f"AI suggests: {'change dose' if action == 'reduce' else action}." + (" You set the dose." if action == "reduce" and not new["dose_default"] else ""),
                   passages=[{"source": _source(p), "text": p["passage"], "section": p["section"], "url": p.get("link") or p["url"]} for p in cited])
        if insulin:   # why no amount is offered, with its place in Chapter 16
            new["passages"] += [{k: p[k] for k in ("source", "text", "section", "url") if k in p}
                                for p in med.get("passages", []) if str(p.get("text", "")).startswith("No amount is given for insulin")]
        if med.get("action") and med["action"] != action:
            table = {"reduce": "decrease the dose", None: "nothing"}.get(med.get("action"), med.get("action"))
            lines = [e for e in med.get("evidence", []) if str(e).startswith('"')][:2]
            new["caution"] = (f"Worth a second look: going by kidney function alone, the dose table (Ch 13, Table 2) says {table}."
                              + (f" The AI's suggestion rests on these lines in her note: {'; '.join(lines)}. Check they still hold." if lines else
                                 " Check the note for what the AI's reason relies on."))
        out.append(new)
    return out


def recommend(base, home_meds, facts, search, band, ask=ask_model, cache_path=CACHE):
    """base: the rule-shaped list for these medicines (shape, evidence, buttons). Returns the same list
    with each action, reason and passages replaced by the checked AI suggestion.
    search(query, k) -> guideline passages; band: her eGFR band's name, or None."""
    passages = {med["key"]: retrieve(med, facts, band, search) for med in home_meds}
    prompt = _prompt(home_meds, facts, passages)
    # The same note always gets the same saved suggestion, on any laptop, with or without a key.
    key = hashlib.sha256((SYSTEM + prompt).encode()).hexdigest()[:16]
    older = hashlib.sha256((SYSTEM + prompt + os.getenv("GROQ_MODEL", "") + "True").encode()).hexdigest()[:16]  # how answers were saved before
    saved = {}
    if cache_path and os.path.exists(cache_path):
        try:
            saved = json.load(open(cache_path, encoding="utf-8"))
        except ValueError:
            saved = {}
    if key in saved or older in saved:
        answer = saved[key if key in saved else older]["answer"]
    else:
        answer, model = ask(SYSTEM, prompt)
        if not isinstance(answer, dict):
            raise ValueError("the model did not answer with a JSON object")
        if cache_path:                                       # the same note gives the same suggestion on every run
            try:
                saved[key] = {"model": model, "answer": answer}
                json.dump(saved, open(cache_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            except OSError as error:
                print(f"recommendation not saved: {error}", file=sys.stderr)
    return apply(base, answer, passages)
