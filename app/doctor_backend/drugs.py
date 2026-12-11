"""Home diabetes drug -> class, by lookup. The language model does not choose the class.

Classes are the list in the issue pack's AGENTS.md. Generic names come from the diabetes
medication table in docs/official/diabetes-challenge.md, plus the usual basal and
mealtime insulins. A name that is not here keeps the class the model gave it, flagged.
"""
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
    ("glp1", ("liraglutide", "semaglutide")),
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
