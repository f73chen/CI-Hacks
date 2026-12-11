# =====================================================================================
#  BEDSIDE MODEL  -  small, explainable hypoglycemia model for the Cohere app (Mrs. Gupta demo)
#  Run in HDN from the home folder AFTER hypo_model_v2.py (needs outputs/cohort and gcs/raw-data).
#  Inputs: only things an admission note contains (age, sex, admission labs + vitals, diabetes meds).
#  Output: outputs/bedside_model.joblib (for HDN file release) + .json copy for reading. Plain numbers only:
#  weights, scaler means/SDs, medians, and 19 percentile points per lab for unit conversion. No patient rows.
#  Runtime: ~2-4 minutes.
# =====================================================================================
import os, warnings, json, time
os.environ["PYTHONWARNINGS"] = "ignore"
warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
from pathlib import Path
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score, brier_score_loss

T0 = time.time()
def log(*a):
    print(f"[{(time.time() - T0) / 60:4.1f} min]", *a, flush=True)

COH, RAW, OUT = Path("outputs/cohort"), Path("gcs/raw-data"), Path("outputs")

def load(split):
    df = pd.read_csv(COH / split / "encounters.csv")
    for t in ["demographics", "baseline", "medications_window0", "labels"]:
        f = COH / split / f"{t}.csv"
        if f.exists():
            cols = ["ENCOUNTER_NUM", "hypo_72h"] if t == "labels" else None
            df = df.merge(pd.read_csv(f, usecols=cols), on="ENCOUNTER_NUM", how="left")
    return df

dev = pd.concat([load("train"), load("valid")], ignore_index=True)
y = dev["hypo_72h"].astype(int).values
groups = dev["PATIENT_DK"].values

LABS = ["lab_glur", "lab_cr", "lab_urea", "lab_alb", "lab_hgb", "lab_iwbcr", "lab_plt", "lab_na", "lab_k",
        "lab_cl", "lab_co2", "lab_mg", "lab_ca", "vital_spulse", "vital_sbpsystolic", "vital_srespirations",
        "vital_stemperature", "vital_so2saturation"]
LABS = [c for c in LABS if c in dev.columns]
# Only drugs that directly cause hypoglycemia. Metformin / DPP-4 / SGLT2 / steroids were dropped after run 1:
# they are rarely given in hospital and their weights reflected confounding ("well enough to take pills"),
# which made "hold all diabetes meds" look harmful - clinically backwards.
MEDS = {"insulin": ["med_68_20_08"], "sulfonylurea": ["med_68_20_20", "med_68_20_"]}
GLUR_LO = float(dev["lab_glur"].quantile(0.10))

def features(df):
    X = pd.DataFrame({"age": df["age"].values, "sex": pd.to_numeric(df["sex"], errors="coerce").values})
    for c in LABS:
        X[c] = df[c].values
    for k, cols in MEDS.items():
        cols = [c for c in cols if c in df.columns]
        X[f"med_{k}"] = (df[cols].fillna(0) > 0).any(axis=1).astype(int).values if cols else 0
    X["glur_low"] = (X["lab_glur"] <= GLUR_LO).astype(int)
    X["insulin_x_cr"] = X["med_insulin"] * X["lab_cr"]
    X["insulin_x_lowalb"] = X["med_insulin"] * (1 - X["lab_alb"])
    X["sulfonylurea_x_cr"] = X["med_sulfonylurea"] * X["lab_cr"]
    return X

X = features(dev)
FEATS = list(X.columns)
log(f"dev {len(X)} rows, {len(FEATS)} bedside inputs")

# ---- choose regularization by 3 x 5-fold grouped CV
def mk(C):
    return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), LogisticRegression(C=C, max_iter=5000))

res = {}
for C in [0.01, 0.03, 0.1, 0.3, 1.0]:
    P = np.zeros((3, len(y)))
    for r in range(3):
        for tr, te in StratifiedGroupKFold(5, shuffle=True, random_state=r).split(X, y, groups):
            P[r, te] = mk(C).fit(X.iloc[tr], y[tr]).predict_proba(X.iloc[te])[:, 1]
    res[C] = (np.mean([roc_auc_score(y, p) for p in P]), P.mean(0))
    log(f"C={C:<5} AUROC={res[C][0]:.3f}")
BEST_C = max(res, key=lambda c: res[c][0])
auc, oof = res[BEST_C]

# ---- calibration (Platt on out-of-fold predictions)
logit = lambda p: np.log(np.clip(p, 1e-6, 1 - 1e-6) / (1 - np.clip(p, 1e-6, 1 - 1e-6)))
cal = LogisticRegression(C=1e6, max_iter=1000).fit(logit(oof).reshape(-1, 1), y)
oof_cal = cal.predict_proba(logit(oof).reshape(-1, 1))[:, 1]
log(f"chosen C={BEST_C}: AUROC {auc:.3f}, Brier {brier_score_loss(y, oof):.4f} -> {brier_score_loss(y, oof_cal):.4f} after calibration")

model = mk(BEST_C).fit(X, y)
imp, sc, lr = model[0], model[1], model[2]

# ---- real-units -> scaled conversion by percentile matching (raw numeric file is in real units)
r = pd.concat([pd.read_csv(RAW / s / f"{s}_numeric_variables.csv") for s in ["train", "valid"]])
r = r[r["variable"].isin(LABS)]
r["numeric_value"] = pd.to_numeric(r["numeric_value"], errors="coerce")
tnum = pd.to_numeric(r["time"], errors="coerce")
r["t"] = tnum if tnum.notna().mean() > 0.95 else pd.to_datetime(r["time"], errors="coerce")
first = r.sort_values("t").groupby(["ENCOUNTER_NUM", "variable"])["numeric_value"].first().unstack()
qs = np.round(np.arange(0.05, 0.951, 0.05), 2)     # 19 coarse percentile points (aggregate only)
base = dev.set_index("ENCOUNTER_NUM")
QMAP = {}
for v in LABS:
    if v in first.columns:
        ids = first[v].dropna().index.intersection(base.index)
        QMAP[v] = {"raw": np.round(first.loc[ids, v].quantile(qs).values, 4).tolist(),
                   "scaled": np.round(base.loc[ids, v].quantile(qs).values, 5).tolist()}
log(f"unit conversion tables built for {len(QMAP)} labs/vitals")

# ---- export as plain numbers
risk_pct = np.round(np.quantile(oof_cal, np.arange(0.05, 0.951, 0.05)), 5).tolist()   # 5th..95th
bundle = {"features": FEATS, "impute_median": imp.statistics_.tolist(), "scale_mean": sc.mean_.tolist(),
          "scale_sd": sc.scale_.tolist(), "coef": lr.coef_[0].tolist(), "intercept": float(lr.intercept_[0]),
          "platt": [float(cal.coef_[0][0]), float(cal.intercept_[0])], "glur_low_scaled": GLUR_LO,
          "qmap": QMAP, "risk_percentiles": risk_pct, "base_rate": float(y.mean()),
          "cv_auroc": float(auc), "C": BEST_C, "n_train": int(len(y)), "n_events": int(y.sum())}
json.dump(bundle, open(OUT / "bedside_model.json", "w"))
import joblib
joblib.dump(bundle, OUT / "bedside_model.joblib")   # a plain dict: loads with joblib alone, no scikit-learn

# ---- same predict function the laptop app will use (numpy only)
def predict(b, vals, age, sex, meds):
    def to_scaled(v, x):
        q = b["qmap"][v]; return float(np.interp(x, q["raw"], q["scaled"]))
    row = {f: np.nan for f in b["features"]}
    row["age"], row["sex"] = age, sex
    for v, x in vals.items():
        if v in b["qmap"]:
            row[v] = to_scaled(v, x)
    for f in b["features"]:
        if f.startswith("med_"):
            row[f] = int(meds.get(f[4:], 0))
    g, cr, alb = row.get("lab_glur", np.nan), row.get("lab_cr", np.nan), row.get("lab_alb", np.nan)
    row["glur_low"] = int(g <= b["glur_low_scaled"]) if not np.isnan(g) else np.nan
    row["insulin_x_cr"] = row["med_insulin"] * cr
    row["insulin_x_lowalb"] = row["med_insulin"] * (1 - alb)
    row["sulfonylurea_x_cr"] = row["med_sulfonylurea"] * cr
    x = np.array([row[f] for f in b["features"]], dtype=float)
    x = np.where(np.isnan(x), b["impute_median"], x)
    z = (x - np.array(b["scale_mean"])) / np.array(b["scale_sd"])
    contrib = z * np.array(b["coef"])
    lin = contrib.sum() + b["intercept"]
    p_raw = 1 / (1 + np.exp(-lin))
    a, c = b["platt"]
    p = 1 / (1 + np.exp(-(a * np.log(p_raw / (1 - p_raw)) + c)))
    rp = b["risk_percentiles"]; pct = int(round(np.interp(p, rp, np.linspace(5, 95, len(rp)), left=0, right=99)))
    return p, pct, pd.Series(contrib, index=b["features"]).sort_values()

GUPTA = {"lab_glur": 4.3, "lab_cr": 234, "lab_alb": 35, "lab_hgb": 108, "lab_iwbcr": 8.7, "lab_plt": 248,
         "lab_na": 134, "lab_k": 4.9, "lab_cl": 102, "lab_co2": 21, "lab_mg": 0.78, "lab_ca": 2.23,
         "vital_spulse": 96, "vital_sbpsystolic": 158, "vital_srespirations": 24, "vital_stemperature": 36.7,
         "vital_so2saturation": 89}
home = {"insulin": 1, "sulfonylurea": 0}   # her metformin/linagliptin/empagliflozin are not model inputs
b = json.load(open(OUT / "bedside_model.json"))

print("\n================ BEDSIDE MODEL ================")
print(f"inputs: {len(FEATS)} | C={BEST_C} | CV AUROC {auc:.3f} | base rate {y.mean():.2%}")
print("\nweights (standardized, + raises risk):")
print(pd.Series(lr.coef_[0], index=FEATS).sort_values().round(3).to_string())
print("\nMrs. Gupta (sex coded 0; check the coding):")
for label, meds in {"insulin continued": home, "insulin held": {**home, "insulin": 0},
                    "if she were also on a sulfonylurea": {**home, "sulfonylurea": 1}}.items():
    p, pct, _ = predict(b, GUPTA, 72, 0, meds)
    print(f"  {label:24s} risk {p:6.2%}  (higher than {pct}% of patients)")
p, pct, contrib = predict(b, GUPTA, 72, 0, home)
print("\n  drivers pushing her risk UP:\n", contrib.tail(6).round(3).to_string())
print("\n  pulling it DOWN:\n", contrib.head(4).round(3).to_string())
print(f"\nsaved outputs/bedside_model.joblib ({os.path.getsize(OUT / 'bedside_model.joblib') // 1024} KB) and .json copy")
print("NEXT: copy outputs/bedside_model.joblib into your shared bucket folder (/home/jupyter/<bucket name>/) and request the download.")
log("done")
