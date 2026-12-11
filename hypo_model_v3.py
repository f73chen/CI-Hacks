# =====================================================================================
#  HYPOGLYCEMIA MODEL v3  -  one-shot: build features, evaluate, choose, calibrate, export
#  v3 changes (review fixes): glucagon (AHFS 68:22.12) and antidotes (92:12) removed as rescue
#  treatments; dextrose-containing IV fluids (e.g. 2/3-1/3 = D3.3%/NaCl 0.3%) removed;
#  n_meds_total counted after removals; exports BOTH a full model and a physiology-only model
#  (no "was it measured" flags, no orders) so the team can choose without re-running.
#  Run from the home folder in HDN (the folder that contains outputs/ and gcs/).
#  Expected runtime: about 5 minutes. Progress lines show elapsed minutes.
#
#  Prediction time = end of the first 8 hours after admission (window 0).
#  Label = any serum glucose < 4.0 mmol/L in hours 0-72 (from the organizers' cohort.py).
#  Leakage rules enforced below:
#    * nothing after hour 8 of the current admission
#    * no glucose values, glucose-test flags, dextrose, glucagon, dextrose IV fluids or "hypo" orders from hours 0-8
#    * outcome / discharge columns never used
#    * prior-admission history only from admissions that ended BEFORE this one started
# =====================================================================================
import os, re, warnings, time, json
os.environ["PYTHONWARNINGS"] = "ignore"      # also silences the parallel worker processes
warnings.filterwarnings("ignore")
import numpy as np, pandas as pd, joblib
from pathlib import Path
from joblib import Parallel, delayed
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score, average_precision_score, brier_score_loss

T0 = time.time()
def log(*a):
    print(f"[{(time.time() - T0) / 60:5.1f} min]", *a, flush=True)

COH, PP, RAW, OUT = Path("outputs/cohort"), Path("gcs/pre-processed"), Path("gcs/raw-data"), Path("outputs")
SPLITS = ["train", "valid", "test"]
WINDOW_H = 8.0          # hours of data allowed after admission
REPS = 3                # repeats of 5-fold grouped CV
GLU_WORDS = ("glu", "glpoc", "hypo", "dextr")      # excluded from hours 0-8 (label leakage)
HYPO_MMOL = 4.0
OUT.mkdir(exist_ok=True)

DEXTROSE_FLUID = re.compile(r"23and13|d5|d10|d50|d70|dext", re.I)   # dextrose-containing IV fluids
RESCUE_MEDS = ["med_40_20_00", "med_68_22_12", "med_92_12_00"]       # dextrose, glucagon, antidotes (rescue for a low)

def is_glucose(name):
    n = str(name).lower()
    if any(k in n for k in GLU_WORDS):
        return True
    return "in_out" in n and bool(DEXTROSE_FLUID.search(n))         # IV fluid that contains dextrose

# -------------------------------------------------------------------------------------
# 1. Cohort
# -------------------------------------------------------------------------------------
def load(split):
    df = pd.read_csv(COH / split / "encounters.csv")
    for t in ["demographics", "baseline", "medications_window0"]:
        df = df.merge(pd.read_csv(COH / split / f"{t}.csv"), on="ENCOUNTER_NUM", how="left")
    lab = COH / split / "labels.csv"
    if lab.exists():
        df = df.merge(pd.read_csv(lab)[["ENCOUNTER_NUM", "hypo_72h"]], on="ENCOUNTER_NUM", how="left")
    df["split"] = split
    return df

D = {s: load(s) for s in SPLITS}
dev = pd.concat([D["train"], D["valid"]], ignore_index=True)
test = D["test"].reset_index(drop=True)
y = dev["hypo_72h"].astype(int).values
groups = dev["PATIENT_DK"].values
log(f"cohort: dev={len(dev)} ({y.sum()} hypo, {y.mean():.2%}), test={len(test)}")

# -------------------------------------------------------------------------------------
# 2. Baseline features (same as the submitted 0.648 model)
# -------------------------------------------------------------------------------------
MED = {"insulin": ["med_68_20_08"], "metformin": ["med_68_20_04"], "dpp4": ["med_68_20_05"],
       "sulfonylurea": ["med_68_20_20", "med_68_20_"], "sglt2": ["med_68_20_18"], "glp1": ["med_68_20_06"],
       "meglitinide": ["med_68_20_16"], "tzd": ["med_68_20_28"], "acarbose": ["med_68_20_02"],
       "steroid": ["med_68_04_00"]}
DIAB = ["insulin", "metformin", "dpp4", "sulfonylurea", "sglt2", "glp1", "meglitinide", "tzd", "acarbose"]
TOP_SERVICES = dev["FROM_SERVICE"].value_counts().index[:6].tolist()
GLUR_LO, GLUR_HI = dev["lab_glur"].quantile([0.1, 0.9])

def base_features(df):
    c = {"ENCOUNTER_NUM": df["ENCOUNTER_NUM"].values,
         "age": df["age"], "sex": pd.to_numeric(df["sex"], errors="coerce"),
         "no_housing": pd.to_numeric(df["no_housing"], errors="coerce"),
         "pre_gim_icu": pd.to_numeric(df["pre_gim_icu"], errors="coerce")}
    for s in TOP_SERVICES:
        c[f"from_{s}"] = (df["FROM_SERVICE"] == s).astype(int)
    for col in [x for x in df.columns if x.startswith(("lab_", "vital_"))]:
        c[col] = df[col]
    raw_meds = [x for x in df.columns if x.startswith("med_") and x not in RESCUE_MEDS]
    for name, mc in MED.items():
        mc = [m for m in mc if m in df.columns]
        c[f"med_{name}"] = (df[mc].fillna(0) > 0).any(axis=1).astype(int) if mc else 0
    for col in raw_meds:
        c["raw_" + col] = df[col].fillna(0)
    X = pd.DataFrame(c)
    X["n_diabetes_classes"] = X[[f"med_{k}" for k in DIAB]].sum(axis=1)
    X["n_meds_total"] = (df[raw_meds].fillna(0) > 0).sum(axis=1).values
    X["glur_sq"] = df["lab_glur"].values ** 2
    X["glur_low"] = (df["lab_glur"] <= GLUR_LO).astype(int).values
    X["glur_high"] = (df["lab_glur"] >= GLUR_HI).astype(int).values
    X["insulin_x_lowalb"] = X["med_insulin"] * (1 - df["lab_alb"].values)
    X["insulin_x_cr"] = X["med_insulin"] * df["lab_cr"].values
    return X.set_index("ENCOUNTER_NUM")

# -------------------------------------------------------------------------------------
# 3. Preprocessed window-0 (first 8 h) numeric + orders, glucose items removed
# -------------------------------------------------------------------------------------
def window0(path):
    parts, w0 = [], None
    for ch in pd.read_csv(path, chunksize=100_000):
        w = "time_window" if "time_window" in ch.columns else "window"
        if w0 is None:
            w0 = ch[w].min()
        parts.append(ch[ch[w] == w0].drop(columns=[w]))
    return pd.concat(parts).groupby("ENCOUNTER_NUM").max()

def pp_extras(split):
    num = window0(PP / split / f"{split}_numeric_timeseries_8hr.csv").add_prefix("w0_")
    ords = window0(PP / split / f"{split}_clinical_orders_on_off_timeseries_8hr.csv").add_prefix("ord_")
    out = num.join(ords, how="outer")
    removed = [c for c in out.columns if is_glucose(c) or "ccc" in c.lower()]
    if split == "train":
        log("window-0 items removed (glucose / dextrose / hypo / critical-care call):", removed)
    out = out[[c for c in out.columns if c not in removed]]
    return out.apply(pd.to_numeric, errors="coerce")

PPX = pd.concat([pp_extras(s) for s in SPLITS])
PPX = PPX[~PPX.index.duplicated()]
log(f"preprocessed window-0 features: {PPX.shape[1]}")

# -------------------------------------------------------------------------------------
# 4. Raw time-stamped data: physiology in real units (hours 0-8), insulin timing, history
# -------------------------------------------------------------------------------------
DIAG = {}

def parse_time(s):
    num = pd.to_numeric(s, errors="coerce")
    if num.notna().mean() > 0.95:
        return num.astype(float), "numeric"
    return pd.to_datetime(s, errors="coerce"), "datetime"

RAWNUM, ANCHOR, TKIND, TSCALE = {}, {}, None, 1.0
try:
    for s in SPLITS:
        r = pd.read_csv(RAW / s / f"{s}_numeric_variables.csv")
        r["variable"] = r["variable"].astype("category")
        r["numeric_value"] = pd.to_numeric(r["numeric_value"], errors="coerce")
        r["t"], TKIND = parse_time(r["time"])
        RAWNUM[s] = r
    allr = pd.concat([RAWNUM[s][["ENCOUNTER_NUM", "t"]] for s in SPLITS])
    if TKIND == "datetime":
        ANCHOR = allr.groupby("ENCOUNTER_NUM")["t"].min()        # first observation ~ admission
        for s in SPLITS:
            r = RAWNUM[s]
            r["rel"] = (r["t"] - r["ENCOUNTER_NUM"].map(ANCHOR)).dt.total_seconds() / 3600
    else:
        stay_len = allr.groupby("ENCOUNTER_NUM")["t"].max().median()
        TSCALE = 1 / 60 if stay_len > 1500 else 1.0              # minutes -> hours if needed
        for s in SPLITS:
            RAWNUM[s]["rel"] = RAWNUM[s]["t"] * TSCALE
    rel_all = pd.concat([RAWNUM[s]["rel"] for s in SPLITS])
    DIAG["time_kind"] = TKIND
    DIAG["time_scale_to_hours"] = TSCALE
    DIAG["share_records_in_first_8h"] = float(((rel_all >= 0) & (rel_all < WINDOW_H)).mean())
    log(f"raw numeric loaded: time={TKIND}, scale={TSCALE}, {DIAG['share_records_in_first_8h']:.1%} of records in hours 0-8")
except Exception as e:
    log("!! raw numeric file could not be used:", repr(e))
    RAWNUM = {}

# 4a. physiology aggregates in hours 0-8 (no glucose)
R8 = pd.DataFrame()
try:
    aggs = []
    for s in SPLITS:
        r = RAWNUM[s]
        w = r[(r["rel"] >= 0) & (r["rel"] < WINDOW_H)]
        w = w[~w["variable"].astype(str).map(is_glucose)]
        a = w.groupby(["ENCOUNTER_NUM", w["variable"].astype(str)])["numeric_value"].agg(["min", "max", "mean"]).unstack()
        a.columns = [f"r8_{v}_{st}" for st, v in a.columns]
        aggs.append(a)
    R8 = pd.concat(aggs)
    R8 = R8[~R8.index.duplicated()]
    cover = R8.reindex(dev["ENCOUNTER_NUM"]).notna().mean()
    R8 = R8[cover[cover >= 0.05].index]
    lo, hi = R8.reindex(dev["ENCOUNTER_NUM"]).quantile(0.01), R8.reindex(dev["ENCOUNTER_NUM"]).quantile(0.99)
    R8 = R8.clip(lo, hi, axis=1)                                  # tame typo values (e.g. pulse 9999)
    log(f"raw first-8h physiology features: {R8.shape[1]}")
except Exception as e:
    log("!! raw first-8h physiology skipped:", repr(e))
    R8 = pd.DataFrame()

# 4b. diabetes drug timing / counts in hours 0-8 from the raw medication file
MT = pd.DataFrame()
try:
    mts = []
    for s in SPLITS:
        m = pd.read_csv(RAW / s / f"{s}_medication_admin.csv")
        m["t"], kind = parse_time(m["admin_time"])
        if kind == "datetime" and len(ANCHOR):
            m["rel"] = (m["t"] - m["ENCOUNTER_NUM"].map(ANCHOR)).dt.total_seconds() / 3600
        else:
            m["rel"] = m["t"] * TSCALE
        m = m[(m["rel"] >= 0) & (m["rel"] < WINDOW_H)]
        code = m["AHFS_CODE"].astype(str).str.replace(r"[^0-9]", "", regex=True)
        m = m.assign(ins=code.str.startswith("682008"),
                     su=code.str.startswith("682020") | (code == "6820"),
                     diab=code.str.startswith("6820"),
                     ster=code.str.startswith("6804"))
        g = m.groupby("ENCOUNTER_NUM")
        f = pd.DataFrame({"mt_n_insulin_8h": g["ins"].sum(), "mt_n_sulfonylurea_8h": g["su"].sum(),
                          "mt_n_diabetes_doses_8h": g["diab"].sum(), "mt_n_steroid_8h": g["ster"].sum()})
        first_ins = m[m["ins"]].groupby("ENCOUNTER_NUM")["rel"].min()
        f["mt_hours_to_first_insulin"] = first_ins
        mts.append(f)
    MT = pd.concat(mts)
    MT = MT[~MT.index.duplicated()]
    log(f"medication timing features: {MT.shape[1]}")
except Exception as e:
    log("!! medication timing skipped:", repr(e))
    MT = pd.DataFrame()

# 4c. history: previous admissions and previous hypoglycemia (admissions that ENDED before this one began)
HX = pd.DataFrame()
try:
    encs = pd.concat([pd.read_csv(RAW / s / f"{s}_encounters.csv", usecols=["ENCOUNTER_NUM", "PATIENT_DK", "ADT_DISCHARGE"])
                      for s in SPLITS]).drop_duplicates("ENCOUNTER_NUM")
    encs["dis"], dkind = parse_time(encs["ADT_DISCHARGE"])
    gl = pd.concat([RAWNUM[s][RAWNUM[s]["variable"].astype(str).map(is_glucose)] for s in SPLITS])
    gl = gl[gl["variable"].astype(str).str.contains("glur|spocgluc|glpoc", case=False, regex=True)]
    gmin = gl.groupby("ENCOUNTER_NUM")["numeric_value"].min()
    encs["glu_min_stay"] = encs["ENCOUNTER_NUM"].map(gmin)
    encs["hypo_stay"] = (encs["glu_min_stay"] < HYPO_MMOL).astype(float).where(encs["glu_min_stay"].notna())
    if dkind == "datetime" and TKIND == "datetime" and len(ANCHOR):
        encs["adm"] = encs["ENCOUNTER_NUM"].map(ANCHOR)
        encs["adm"] = encs["adm"].fillna(encs["dis"])
        DIAG["history_ordering"] = "previous discharge < this admission"
    else:
        encs["adm"] = encs["dis"]
        DIAG["history_ordering"] = "previous discharge < this discharge (fallback)"
    cur = encs[["ENCOUNTER_NUM", "PATIENT_DK", "adm"]]
    prev = encs[["PATIENT_DK", "ENCOUNTER_NUM", "dis", "hypo_stay", "glu_min_stay"]].rename(columns={"ENCOUNTER_NUM": "prev"})
    pairs = cur.merge(prev, on="PATIENT_DK")
    pairs = pairs[(pairs["prev"] != pairs["ENCOUNTER_NUM"]) & (pairs["dis"] < pairs["adm"])]
    HX = pairs.groupby("ENCOUNTER_NUM").agg(hx_n_prior_admissions=("prev", "size"),
                                            hx_prior_hypo=("hypo_stay", "max"),
                                            hx_prior_glucose_min=("glu_min_stay", "min"))
    log(f"history built ({DIAG['history_ordering']}): {len(HX)} encounters have an earlier admission")
except Exception as e:
    log("!! history features skipped:", repr(e))
    HX = pd.DataFrame()
RAWNUM = None   # free memory

# -------------------------------------------------------------------------------------
# 5. Assemble feature sets
# -------------------------------------------------------------------------------------
def assemble(df):
    ids = df["ENCOUNTER_NUM"].values
    B = base_features(df).reindex(ids)
    P = PPX.reindex(ids)
    H = HX.reindex(ids) if len(HX) else pd.DataFrame(index=ids)
    if len(HX):
        H["hx_n_prior_admissions"] = H["hx_n_prior_admissions"].fillna(0)
        H["hx_prior_hypo"] = H["hx_prior_hypo"].fillna(0)
    R = R8.reindex(ids) if len(R8) else pd.DataFrame(index=ids)
    M = MT.reindex(ids) if len(MT) else pd.DataFrame(index=ids)
    if len(MT):
        for c in M.columns:
            M[c] = M[c].fillna(WINDOW_H if c == "mt_hours_to_first_insulin" else 0)
    return {k: v.reset_index(drop=True) for k, v in dict(B=B, P=P, H=H, R=R, M=M).items()}

A_dev, A_test = assemble(dev), assemble(test)

def combine(parts, A):
    return pd.concat([A[p] for p in parts], axis=1)

def is_process(c):
    return "_measured" in c or c.startswith("ord_") or c == "n_meds_total"   # incl. *_measured_last flags

SETS = {"FULL (base + first-8h, incl. process)": ["B", "P"],
        "PHYSIO (base + first-8h, no process)": ["B", "P"]}
FS = {}
for name, parts in SETS.items():
    X = combine(parts, A_dev)
    X = X.loc[:, X.notna().any() & (X.std() > 0)]
    X = X.loc[:, ~X.columns.duplicated()]
    FS[name] = X
XF = FS["PHYSIO (base + first-8h, no process)"]
FS["PHYSIO (base + first-8h, no process)"] = XF[[c for c in XF.columns if not is_process(c)]]
for k, X in FS.items():
    log(f"{k}: {X.shape[1]} features")

# leakage guard: no glucose / dextrose / hypo items from hours 0-8, no outcome columns
BANNED = ["post_gim_icu", "death", "palliative", "outcome", "time_to_event", "adt_discharge", "ccc",
          "40_20_00", "68_22_12", "92_12_00", "dextrose", "glucagon"]
for k, X in FS.items():
    bad = [c for c in X.columns if (c.startswith(("w0_", "ord_", "r8_")) and is_glucose(c))
           or any(b in c.lower() for b in BANNED)]
    assert not bad, f"leaky columns in {k}: {bad[:10]}"
assert not [c for c in FS["PHYSIO (base + first-8h, no process)"].columns if is_process(c)], "process feature in PHYSIO"
log("leakage guard passed (PHYSIO set has no _measured flags, no orders, no medication count)")

# quick sanity: history signal
if "hx_prior_hypo" in XF.columns:
    hx = XF["hx_prior_hypo"].values
    DIAG["prior_hypo_patients"] = int(hx.sum())
    DIAG["hypo_rate_if_prior_hypo"] = float(y[hx == 1].mean()) if hx.sum() else None
    DIAG["hypo_rate_if_no_prior_hypo"] = float(y[hx == 0].mean())

# -------------------------------------------------------------------------------------
# 6. Evaluation harness: repeated grouped 5-fold CV
# -------------------------------------------------------------------------------------
def LR2(C):
    return lambda: make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), LogisticRegression(C=C, max_iter=3000))
def LR1(C):
    return lambda: make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                                 LogisticRegression(C=C, penalty="l1", solver="liblinear", max_iter=3000))
def HGB():
    # median-imputed first, so boosting cannot learn "was this test done" from missing values (a process signal)
    return lambda: make_pipeline(SimpleImputer(strategy="median"), HistGradientBoostingClassifier(max_depth=3, learning_rate=0.03, max_iter=300, min_samples_leaf=50,
                                                  l2_regularization=5.0, random_state=0))
MODELS = {"LR-L2 C=0.003": LR2(0.003), "LR-L2 C=0.01": LR2(0.01), "LR-L2 C=0.03": LR2(0.03),
          "LR-L1 C=0.05": LR1(0.05), "HGB": HGB()}

def oof(make, X):
    def one(r):
        p = np.zeros(len(y))
        for tr, te in StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=r).split(X, y, groups):
            p[te] = make().fit(X.iloc[tr], y[tr]).predict_proba(X.iloc[te])[:, 1]
        return p
    return np.array(Parallel(n_jobs=-1)(delayed(one)(r) for r in range(REPS)))

def logit(p):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))

def summarize(P):
    pm = P.mean(0)
    aucs = [roc_auc_score(y, p) for p in P]
    cal = LogisticRegression(C=1e6, max_iter=1000).fit(logit(pm).reshape(-1, 1), y)
    return dict(auroc=np.mean(aucs), auroc_sd=np.std(aucs), auprc=average_precision_score(y, pm),
                brier=brier_score_loss(y, pm), cal_slope=cal.coef_[0][0], mean_pred=pm.mean())

rows, OOF = [], {}
for sname, X in FS.items():
    for mname, mk in MODELS.items():
        P = oof(mk, X)
        OOF[(sname, mname)] = P
        rows.append(dict(set=sname, model=mname, n_features=X.shape[1], **summarize(P)))
        log(f"{sname[:2]} {mname:14s} AUROC={rows[-1]['auroc']:.3f}±{rows[-1]['auroc_sd']:.3f}")
    # blend: best LR of this set + HGB
    lr_best = max([m for m in MODELS if m.startswith("LR")], key=lambda m: summarize(OOF[(sname, m)])["auroc"])
    Pb = (OOF[(sname, lr_best)] + OOF[(sname, "HGB")]) / 2
    OOF[(sname, f"blend({lr_best}+HGB)")] = Pb
    rows.append(dict(set=sname, model=f"blend({lr_best}+HGB)", n_features=X.shape[1], **summarize(Pb)))

res = pd.DataFrame(rows).sort_values("auroc", ascending=False)
pd.set_option("display.width", 200, "display.max_columns", 20)
print("\n================ RESULTS (mean over", REPS, "x 5-fold grouped CV) ================")
print(res.round(4).to_string(index=False))

# -------------------------------------------------------------------------------------
# 7-8. For EACH feature set: pick the model (best AUROC, prefer logistic within 0.01),
#      recalibrate if needed, report, fit on all train+valid, predict test, export.
# -------------------------------------------------------------------------------------
def fit_final(model_name, X):
    if model_name.startswith("blend"):
        lr_name = model_name[len("blend("):-len("+HGB)")]
        return ("blend", MODELS[lr_name]().fit(X, y), MODELS["HGB"]().fit(X, y))
    return ("single", MODELS[model_name]().fit(X, y))

def predict(final, recal, X):
    if final[0] == "blend":
        p = (final[1].predict_proba(X)[:, 1] + final[2].predict_proba(X)[:, 1]) / 2
    else:
        p = final[1].predict_proba(X)[:, 1]
    return recal.predict_proba(logit(p).reshape(-1, 1))[:, 1] if recal is not None else p

rng = np.random.default_rng(0)
upat = np.unique(groups)
idx_by_pat = pd.Series(np.arange(len(y))).groupby(groups).apply(list)
SUMMARY = []

def finalize(set_name, tag):
    r = res[res["set"] == set_name]
    best = r["auroc"].max()
    cand = r[r["auroc"] >= best - 0.01].copy()
    cand["p_model"] = cand["model"].map(lambda m: 0 if m.startswith("LR") else (1 if m.startswith("blend") else 2))
    pick = cand.sort_values(["p_model", "auroc"], ascending=[True, False]).iloc[0]
    X = FS[set_name]
    Psel = OOF[(set_name, pick["model"])].mean(0)
    need_recal = not (0.8 <= pick["cal_slope"] <= 1.25) or abs(pick["mean_pred"] - y.mean()) > 0.005
    recal = LogisticRegression(C=1e6, max_iter=1000).fit(logit(Psel).reshape(-1, 1), y) if need_recal else None
    Pcal = recal.predict_proba(logit(Psel).reshape(-1, 1))[:, 1] if need_recal else Psel

    boots = []
    for _ in range(500):
        sel = np.concatenate([idx_by_pat[p] for p in rng.choice(upat, len(upat))])
        if y[sel].sum() > 0:
            boots.append(roc_auc_score(y[sel], Pcal[sel]))
    ci = np.percentile(boots, [2.5, 97.5])

    t = pd.DataFrame({"p": Pcal, "y": y})
    t["bin"] = pd.qcut(t["p"], 5, duplicates="drop")
    cal_table = t.groupby("bin", observed=True).agg(n=("y", "size"), predicted=("p", "mean"), observed=("y", "mean"))
    # confusion matrix if the top 20% highest-risk patients are flagged
    thr = np.quantile(Pcal, 0.8)
    flag = Pcal >= thr
    tp, fp = int((flag & (y == 1)).sum()), int((flag & (y == 0)).sum())
    fn, tn = int((~flag & (y == 1)).sum()), int((~flag & (y == 0)).sum())

    final = fit_final(pick["model"], X)
    Xtest = combine(SETS[set_name], A_test)
    Xtest = Xtest.loc[:, ~Xtest.columns.duplicated()].reindex(columns=X.columns)
    ptest = predict(final, recal, Xtest)
    pd.DataFrame({"encounter_num": test["ENCOUNTER_NUM"].values, "predicted_probability": ptest}) \
      .to_csv(OUT / f"test_predictions_v3_{tag}.csv", index=False)
    joblib.dump({"final": final, "recal": recal, "features": list(X.columns), "set": set_name, "model": pick["model"],
                 "GLUR_LO": GLUR_LO, "GLUR_HI": GLUR_HI, "TOP_SERVICES": TOP_SERVICES, "diag": DIAG},
                OUT / f"hypo_model_v3_{tag}.joblib")

    lr = final[1]
    coef = pd.Series(lr[-1].coef_[0], index=lr[:-1].get_feature_names_out()).sort_values() if hasattr(lr, "steps") else pd.Series(dtype=float)

    print(f"\n================ {tag.upper()}: {set_name} ================")
    print(f"model: {pick['model']} | {X.shape[1]} inputs")
    print(f"CV AUROC {pick['auroc']:.3f} (sd {pick['auroc_sd']:.3f}), 95% CI {ci[0]:.3f}-{ci[1]:.3f} | AUPRC {pick['auprc']:.3f}")
    print(f"Brier {brier_score_loss(y, Pcal):.4f}, calibration slope before recal {pick['cal_slope']:.2f}, recalibrated: {need_recal}")
    print("calibration by fifth of predicted risk:\n", cal_table.round(3).to_string())
    print(f"flag top 20% (risk >= {thr:.3f}): caught {tp}/{tp + fn} lows ({tp / (tp + fn):.0%}), "
          f"false alarms {fp}, missed {fn}, correctly not flagged {tn}; PPV {tp / (tp + fp):.1%}, NPV {tn / (tn + fn):.1%}")
    if len(coef):
        print("top risk-raising inputs:\n", coef.tail(12).round(3).to_string())
        print("top protective inputs:\n", coef.head(8).round(3).to_string())
    print(f"test predictions: {len(ptest)} rows, mean {ptest.mean():.4f} -> outputs/test_predictions_v3_{tag}.csv")
    SUMMARY.append((tag, pick["model"], X.shape[1], pick["auroc"], ci[0], ci[1]))

finalize("FULL (base + first-8h, incl. process)", "full")
finalize("PHYSIO (base + first-8h, no process)", "physio")
res.to_csv(OUT / "model_v3_results.csv", index=False)

print("\n================ DECISION SUMMARY ================")
for tag, m, n, a, lo, hi in SUMMARY:
    print(f"{tag:7s} {m:26s} {n:4d} inputs   CV AUROC {a:.3f}  (95% CI {lo:.3f}-{hi:.3f})")
print("Submit ONE of: outputs/test_predictions_v3_full.csv  or  outputs/test_predictions_v3_physio.csv")
log("done")
