"""Home diabetes drug -> class, rule key and worded home dose. Lookups and arithmetic, no model.

Classes are the list in the issue pack's AGENTS.md. Generic names come from the diabetes
medication table in docs/official/diabetes-challenge.md, plus the usual basal and
mealtime insulins. A name that is not here keeps the class the model gave it, flagged.
"""
import re

CLASSES = ("insulin_basal", "insulin_other", "metformin", "sglt2", "dpp4", "sulfonylurea",
           "meglitinide", "glp1", "tzd", "acarbose")

# Order matters: the first name found inside the drug text decides.
_LOOKUP = (
    ("insulin_basal", ("glargine", "detemir", "degludec", "nph", "lantus", "basaglar", "toujeo",
                       "levemir", "tresiba", "humulin n")),
    ("insulin_other", ("aspart", "lispro", "glulisine", "novorapid", "humalog", "apidra", "fiasp",
                       "humulin", "novolin", "novomix", "insulin")),
    ("metformin", ("metformin",)),
    ("sglt2", ("empagliflozin", "canagliflozin", "dapagliflozin")),
    ("dpp4", ("sitagliptin", "linagliptin", "saxagliptin")),
    ("sulfonylurea", ("gliclazide", "glimepiride", "glyburide", "tolbutamide", "chlorpropamide")),
    ("meglitinide", ("nateglinide", "repaglinide")),
    ("glp1", ("liraglutide", "semaglutide", "dulaglutide", "tirzepatide")),
    ("tzd", ("rosiglitazone", "pioglitazone")),
    ("acarbose", ("acarbose",)),
)


def drug_class(drug):
    """Returns the class for a drug name, or None when the name is not in the table."""
    text = " ".join(str(drug).lower().split())
    for cls, names in _LOOKUP:
        if any(name in text for name in names):
            return cls
    return None


def drug_key(drug, cls):
    """The name a rule is stored under: the class for an insulin, else the generic name."""
    if cls in ("insulin_basal", "insulin_other"):
        return cls
    text = " ".join(str(drug).lower().split())
    for _, names in _LOOKUP:
        for name in names:
            if name in text:
                return name
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")


# Only the plain daily schedules. "PRN", "weekly" and anything else stay as the note wrote them.
_TIMES_A_DAY = {
    1: ("daily", "once daily", "once a day", "od", "qd", "q24h", "nightly", "qhs", "at bedtime", "qam",
        "every morning"),
    2: ("bid", "twice daily", "twice a day", "q12h"),
    3: ("tid", "three times daily", "three times a day", "q8h"),
    4: ("qid", "four times daily", "four times a day", "q6h"),
}
_TIMES_WORDS = {1: "once daily", 2: "twice daily", 3: "three times daily", 4: "four times daily"}
_ROUTES = ("po", "sc", "subcut", "subcutaneous", "subcutaneously", "orally")


def home_dose(dose, frequency):
    """Dose and frequency as the note wrote them -> (wording for the screen, total mg a day or None).

    The total is worked out here, never by the model. Insulin units get no total.
    """
    written = " ".join(part.strip() for part in (dose, frequency) if part and part.strip())
    words = str(frequency or "").lower().replace("by mouth", " ").split()
    schedule = " ".join(word for word in words if word not in _ROUTES)
    times = next((n for n, forms in _TIMES_A_DAY.items() if schedule in forms), None)
    amount = re.fullmatch(r"([\d,]*\d(?:\.\d+)?)\s*(mg|g|units?)", str(dose or "").strip().lower())
    if times is None or amount is None:
        return written or "dose not in the note", None
    text = f"{dose.strip()} {_TIMES_WORDS[times]}"
    if amount[2].startswith("unit"):
        return text, None
    daily = float(amount[1].replace(",", "")) * times * (1000 if amount[2] == "g" else 1)
    daily = int(daily) if daily.is_integer() else round(daily, 3)
    return (text if times == 1 else f"{text} ({daily:,} mg a day)"), daily
