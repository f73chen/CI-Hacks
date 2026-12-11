"""Chapter 13's tables and figure, as passages the guideline search can find.

On the guideline page Table 1, Table 2 and Figure 1 are pictures, so their content is not in the
chapter's text. The team typed Table 2 in by hand (app/doctor_backend/rules.py, TABLE2); this file
writes each cell out as one sentence, so the index holds it and a recommendation can cite it.
The Table 1 and Figure 1 lines were read from their pictures on Dec 11 as well.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir, "app", "doctor_backend"))
import rules  # noqa: E402

TITLE = "Pharmacologic Glycemic Management of Type 2 Diabetes in Adults: 2024 Update (Diabetes Canada, Chapter 13)"
TABLE_2, TABLE_1, FIGURE_1 = "Table 2, kidney function and dose", "Table 1, antihyperglycemic agents", "Figure 1, choosing glucose-lowering therapy"
EGFR_IN_BAND = (60, 45, 30, 25, 20, 15, 10)   # one eGFR inside each of TABLE2's bands, in order
TABLE_1_LINES = (
    "Risk of hypoglycemia by drug class. Insulins: significant risk. Secretagogues (sulfonylureas such as gliclazide, "
    "glimepiride and glyburide, and the meglitinide repaglinide): minimal to moderate risk. Metformin, acarbose, DPP4 "
    "inhibitors, GLP1 receptor agonists, tirzepatide, SGLT2 inhibitors and thiazolidinediones: negligible risk.",
    "Secretagogues. Gliclazide is preferred over glyburide due to its lower risk of hypoglycemia.",
    "SGLT2 inhibitors (canagliflozin, dapagliflozin, empagliflozin). " + rules.SGLT2_HOLD["text"].rsplit(" Whether", 1)[0],
)
FIGURE_1_LINES = (
    "For people with heart failure, an SGLT2 inhibitor (canagliflozin, dapagliflozin, empagliflozin) with demonstrated "
    "benefit is the agent to use. For chronic kidney disease, an SGLT2 inhibitor, and consider a GLP1 receptor agonist. "
    "For high cardiovascular risk, a GLP1 receptor agonist or an SGLT2 inhibitor.",
)


ANCHORS = {TABLE_2: "tbl2", TABLE_1: "tbl1", FIGURE_1: "fig1"}   # the page's own ids for the pictures


def _chunk(n, section, text, drug=None):
    return {"id": f"type-2-tables-{n}", "doc": "type-2", "title": TITLE, "url": rules.CH13, "section": section, "anchor": ANCHORS[section],
            "text": text, "from_picture": True, **({"drug": drug} if drug else {})}


def table_chunks():
    """One passage per Table 2 cell, plus the Table 1 and Figure 1 lines."""
    chunks = []
    for key in rules.TABLE2["drugs"]:
        insulin = key == "insulin"
        med = {"key": "insulin_basal" if insulin else key, "cls": "insulin_basal" if insulin else "other"}
        name = "Insulins (basal, bolus and premixed)" if insulin else key.capitalize()
        for egfr in EGFR_IN_BAND:
            cell = rules.cell_for(med, egfr)
            if cell:
                chunks.append(_chunk(len(chunks), TABLE_2, f"Table 2, maximum daily dose by kidney function (eGFR). {name}. {cell['text']}", key))
    chunks += [_chunk(len(chunks) + i, TABLE_1, "Table 1. " + line) for i, line in enumerate(TABLE_1_LINES)]
    chunks += [_chunk(len(chunks) + i, FIGURE_1, "Figure 1. " + line) for i, line in enumerate(FIGURE_1_LINES)]
    return chunks
