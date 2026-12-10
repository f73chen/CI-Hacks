"""Tests for evaluate.py, the evaluation tables, on fake data only.

Status: prep code written before kickoff, as inspiration. It isn't a design decision,
and nothing here is chosen for the team. These tests check the statistics against known
answers, the bootstrap against its grouping, and every table against MIN_CELL.
Tested: on fake data only, in a laptop copy of HDN's package versions (Python 3.10.17,
numpy 1.25.2, pandas 2.2.0, scikit-learn 1.4.0, scipy 1.11.4, statsmodels 0.14.1).

Assumptions, unchecked until confirmed after kickoff:
  * None beyond those in the modules under test.

Open choices (settings with no default, in config.py):
  * None. Tests set the values they need with config.temporary() or explicit arguments.

Run from the repo root:
    ~/.venvs/hdn-mirror/bin/python -m unittest discover -s stage1/tests -t .
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import unittest
import warnings

import numpy as np
import pandas as pd

from stage1 import config, fake_data as fd
from stage1 import safe_output as so

HAVE_DEPS = importlib.util.find_spec("sklearn") is not None and importlib.util.find_spec("statsmodels") is not None
if HAVE_DEPS:   # the HDN mirror has them. The repo's app environment doesn't.
    import statsmodels.api as sm
    from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
    from sklearn.model_selection import RepeatedStratifiedKFold

    from stage1 import evaluate as ev, models
needs_deps = unittest.skipUnless(HAVE_DEPS, "evaluate.py needs scikit-learn and statsmodels")

K = 10  # a made-up minimum cell size for tests, not a recommendation
SENTINELS = ("SENTINEL_ID_4821", "SENTINEL_NOTE_7310", "SENTINEL_RARE_2290", "SENTINEL_TEST_5517",
             "0.0123456789", "0.012346")


def simulated(n=4000, seed=0, shift=0.0, scale=1.0):
    """Outcomes drawn from known risks, and predictions off by a known shift and scale in logit."""
    rng = np.random.default_rng(config.derive_seed(f"test_evaluate_{seed}"))
    logit = rng.normal(-1.0, 1.5, n)
    y = (rng.random(n) < 1.0 / (1.0 + np.exp(-logit))).astype(int)
    risk = 1.0 / (1.0 + np.exp(-(shift + scale * logit)))
    return y, risk


def printed(table, title=None):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        so.print_table(table, title)
    return out.getvalue()


def estimate(table, metric):
    return table.loc[table["metric"] == metric, "estimate"].iloc[0]


def band_passes(n, events, k):
    """The rule suppress_rows() applies to one row: no rows, or at least k rows, events, and non-events."""
    return n == 0 or (n >= k and events >= k and n - events >= k)


def shown_thresholds(table, column):
    return [float(t) for t, v in zip(table["threshold"], table[column]) if v != so.SUPPRESSED]


def bands_between(y, risk, thresholds):
    """(rows, events) in each band of risk that the given thresholds cut out, the two end bands included."""
    cuts = sorted(set(thresholds))
    if not cuts:
        return []   # nothing shown, so no band is cut out
    edges = [-np.inf] + cuts + [np.inf]
    out = []
    for low, high in zip(edges, edges[1:]):
        inside = (risk >= low) & (risk < high)
        out.append((int(inside.sum()), int(y[inside].sum())))
    return out


def bands_rebuilt(table, n, events):
    """The bands a reader rebuilds from a printed threshold table, knowing the rows and events in all.

    Each shown row gives the rows flagged and the events among them, from the flagged
    fraction and the sensitivity, so two shown rows can be subtracted.
    """
    shown = sorted((float(r["threshold"]), round(float(r["flagged_fraction"]) * n), round(float(r["sensitivity"]) * events))
                   for _, r in table.iterrows() if r["sensitivity"] != so.SUPPRESSED)
    if not shown:
        return []
    cumulative = [(n, events)] + [(flagged, tp) for _, flagged, tp in shown] + [(0, 0)]
    return [(a[0] - b[0], a[1] - b[1]) for a, b in zip(cumulative, cumulative[1:])]


def one_row_between_two_thresholds():
    """Invented values: 40 low-risk rows (10 events), 1 row at 0.32 (no event), 40 high-risk rows (20 events)."""
    y = np.array([1] * 10 + [0] * 30 + [0] + [1] * 20 + [0] * 20)
    risk = np.array([0.1] * 40 + [0.32] + [0.6] * 40)
    return y, risk


def a_small_band_beside_empty_bands():
    """Invented bands of rows and events at thresholds 0.1 to 0.5: 60 and 20, none, 3 and 1, none, 80 and 30, 30 and 12."""
    parts = [(0.05, 60, 20), (0.25, 3, 1), (0.45, 80, 30), (0.7, 30, 12)]
    y = np.concatenate([[1] * e + [0] * (n - e) for _, n, e in parts])
    risk = np.concatenate([[r] * n for r, n, _ in parts])
    return y, risk, [0.1, 0.2, 0.3, 0.4, 0.5]


@needs_deps
class MetricTests(unittest.TestCase):
    def test_discrimination_and_brier_match_scikit_learn(self):
        y, risk = simulated(n=800)
        self.assertAlmostEqual(ev.auroc(y, risk), roc_auc_score(y, risk), places=12)
        self.assertAlmostEqual(ev.auprc(y, risk), average_precision_score(y, risk), places=12)
        self.assertAlmostEqual(ev.brier(y, risk), brier_score_loss(y, risk), places=12)
        self.assertTrue(np.isnan(ev.auroc(np.zeros(5, dtype=int), np.linspace(0.1, 0.5, 5))))

    def test_weights_equal_replicated_rows(self):
        """The bootstrap weights rows by how often their group was drawn, so this must hold."""
        y, risk = simulated(n=500, seed=1)
        weights = np.random.default_rng(config.derive_seed("test_weights")).integers(0, 4, len(y))
        rows = np.repeat(np.arange(len(y)), weights)
        for name in ("auroc", "auprc", "brier", "calibration_in_the_large", "calibration_slope", "mean_risk"):
            with self.subTest(name):
                self.assertAlmostEqual(ev.compute_metric(name, y, risk, weights),
                                       ev.compute_metric(name, y[rows], risk[rows]), places=8)

    def test_calibration_recovers_known_miscalibration(self):
        y, risk = simulated(n=20000, seed=2)
        self.assertAlmostEqual(ev.calibration_in_the_large(y, risk), 0.0, delta=0.06)
        self.assertAlmostEqual(ev.calibration_slope(y, risk), 1.0, delta=0.06)
        _, too_high = simulated(n=20000, seed=2, shift=1.0)
        self.assertAlmostEqual(ev.calibration_in_the_large(y, too_high), -1.0, delta=0.08)
        _, too_extreme = simulated(n=20000, seed=2, scale=2.0)
        self.assertAlmostEqual(ev.calibration_slope(y, too_extreme), 0.5, delta=0.04)

    def test_calibration_in_the_large_is_the_offset_intercept_not_the_joint_one(self):
        y, risk = simulated(n=3000, seed=3, shift=0.4, scale=1.6)
        logit = np.log(risk / (1 - risk))
        offset_fit = sm.GLM(y, np.ones((len(y), 1)), family=sm.families.Binomial(), offset=logit).fit()
        joint_fit = sm.GLM(y, sm.add_constant(logit), family=sm.families.Binomial()).fit()
        self.assertAlmostEqual(ev.calibration_in_the_large(y, risk), offset_fit.params[0], places=8)
        self.assertAlmostEqual(ev.calibration_slope(y, risk), joint_fit.params[1], places=8)
        self.assertGreater(abs(offset_fit.params[0] - joint_fit.params[0]), 0.05)

    def test_risks_of_exactly_0_and_1_are_clipped_before_the_logit(self):
        y, risk = simulated(n=1000, seed=4)
        clipped = np.where(risk < 0.05, 0.0, np.where(risk > 0.95, 1.0, risk))   # like a linear probability model
        for name in ("calibration_in_the_large", "calibration_slope"):
            self.assertTrue(np.isfinite(ev.compute_metric(name, y, clipped)), name)
        self.assertAlmostEqual(ev.clipped_logit(np.array([0.0]))[0], np.log(ev.EPSILON / (1 - ev.EPSILON)))

    def test_calibration_in_the_large_solves_its_score_equation_where_irls_diverges(self):
        """[Tested] statsmodels 0.14.1 IRLS diverged on these clipped risks and still reported converged=True."""
        rng = np.random.default_rng(94)   # a made-up case like a linear probability model's clipped output
        n = int(rng.integers(20, 60))
        risk = rng.uniform(0.02, 0.98, size=n)
        y = (rng.uniform(size=n) < risk).astype(float)
        risk[(rng.uniform(size=n) < 0.3) & (y == 0)] = 0.0
        risk[(rng.uniform(size=n) < 0.15) & (y == 1)] = 1.0
        offset = ev.clipped_logit(risk)
        with warnings.catch_warnings(), np.errstate(all="ignore"):
            warnings.simplefilter("ignore")
            fit = sm.GLM(y, np.ones((n, 1)), family=sm.families.Binomial(), offset=offset).fit()
        self.assertTrue(fit.converged)
        self.assertGreater(abs(fit.params[0]), 1e6)
        self.assertFalse(ev._solves_score_equations(y, np.ones((n, 1)), fit.params, offset))
        a = ev.calibration_in_the_large(y, risk)
        self.assertLess(abs(a), 5.0)
        self.assertAlmostEqual(float(np.sum(y - 1.0 / (1.0 + np.exp(-(a + offset))))), 0.0, places=9)
        self.assertTrue(ev._solves_score_equations(y, np.ones((n, 1)), np.array([a]), offset))

    def test_statsmodels_reports_convergence_on_separated_data(self):
        """[Tested] statsmodels 0.14.1 returns converged=True with a huge slope when classes separate."""
        x = np.linspace(-3, 3, 200)
        y = (x > 0).astype(int)
        with warnings.catch_warnings(), np.errstate(all="ignore"):
            warnings.simplefilter("ignore")
            fit = sm.GLM(y, sm.add_constant(x), family=sm.families.Binomial()).fit()
        self.assertTrue(fit.converged)
        self.assertGreater(abs(fit.params[1]), 100)
        self.assertTrue(np.isnan(ev.logistic_line(x, y)[1]))   # this module reports no finite fit instead

    def test_separation_shows_as_not_estimable(self):
        y = np.r_[np.zeros(50, dtype=int), np.ones(50, dtype=int)]
        risk = np.r_[np.full(50, 0.1), np.full(50, 0.9)]
        table = ev.metric_table(y, risk, bootstrap=False, min_cell=K)
        self.assertEqual(estimate(table, "calibration_slope"), ev.NOT_ESTIMABLE)
        self.assertEqual(estimate(table, "auroc"), 1.0)
        self.assertTrue(np.isfinite(ev.calibration_in_the_large(y, risk)))

    def test_threshold_metrics_match_hand_counts(self):
        y = np.array([1, 1, 1, 0, 0, 0, 0, 0])
        risk = np.array([0.9, 0.6, 0.2, 0.7, 0.4, 0.3, 0.1, 0.05])
        # At 0.5: TP 2, FP 1, FN 1, TN 4.
        expected = {"sensitivity": 2 / 3, "specificity": 4 / 5, "ppv": 2 / 3, "npv": 4 / 5, "accuracy": 6 / 8,
                    "f1": 4 / 6, "balanced_accuracy": (2 / 3 + 4 / 5) / 2, "flagged_fraction": 3 / 8}
        for name, value in expected.items():
            self.assertAlmostEqual(ev.compute_metric(name, y, risk, threshold=0.5), value, places=12, msg=name)
        with self.assertRaises(ev.EvaluationError):
            ev.compute_metric("sensitivity", y, risk)


@needs_deps
class TableTests(unittest.TestCase):
    def test_calibration_bins_merge_until_each_holds_min_cell(self):
        y, risk = simulated(n=1000, seed=5)
        table = ev.calibration_table(y, risk, bins=20, min_cell=K)
        self.assertTrue(so.is_aggregate(table))
        self.assertEqual(int(table["n"].sum()), len(y))
        self.assertGreater(len(table), 2)
        for _, row in table.iterrows():
            self.assertRegex(row["risk_bins"], r"^\d+(-\d+)? of 20$")   # ranks, never risk values
            self.assertTrue(row["n"] >= K and row["events"] >= K and row["non_events"] >= K)
        observed = (table["events"] / table["n"]).round(4)
        np.testing.assert_allclose(table["observed_rate"].astype(float), observed)

    def test_calibration_table_suppresses_a_set_too_small_to_show(self):
        y = np.r_[np.zeros(30, dtype=int), np.ones(4, dtype=int)]
        risk = np.linspace(0.05, 0.6, len(y))
        table = ev.calibration_table(y, risk, min_cell=K)
        self.assertEqual(len(table), 1)
        self.assertEqual(table["risk_bins"].iloc[0], "1 group suppressed")
        self.assertEqual(table["mean_risk"].iloc[0], so.SUPPRESSED)

    def test_risk_histogram_hides_small_bins_with_their_complement(self):
        y = np.r_[np.tile([1, 0, 0, 0], 50), np.tile([1, 1, 0, 0], 50), [1, 0, 1]]
        risk = np.r_[np.full(200, 0.05), np.full(200, 0.55), np.full(3, 0.95)]
        table = ev.risk_histogram(y, risk, bins=10, min_cell=K)
        labels = list(table["risk_range"])
        self.assertNotIn("[0.90, 1.00]", labels)
        self.assertIn("2 groups suppressed", labels)
        total = table[table["risk_range"] == "Total"].iloc[0]
        self.assertEqual(total["n"], len(y))
        merged = table[table["risk_range"] == "2 groups suppressed"].iloc[0]
        self.assertEqual(merged["n"], 203)
        merged_bins = ev.risk_histogram(y, risk, bins=10, min_cell=K, merge_sparse=True)
        self.assertEqual(list(merged_bins["risk_range"]), ["[0.00, 0.10)", "[0.10, 1.00]", "Total"])

    def test_decision_curve_matches_hand_computation(self):
        # The band between the two thresholds holds 0.4 (no event) and 0.3 (an event), so it passes min_cell=1.
        y = np.array([1, 1, 0, 0, 1, 0, 0, 0, 1])
        risk = np.array([0.9, 0.6, 0.55, 0.2, 0.15, 0.1, 0.4, 0.05, 0.3])
        table = ev.decision_curve(y, risk, thresholds=[0.25, 0.5], min_cell=1)
        # At 0.25: TP 3, FP 2, so 3/9 - 2/9 x 1/3. At 0.5: TP 2, FP 1, so 2/9 - 1/9 x 1.
        np.testing.assert_allclose(table["net_benefit_model"].astype(float), [3 / 9 - 2 / 9 / 3, 1 / 9], atol=1e-6)
        np.testing.assert_allclose(table["net_benefit_treat_all"].astype(float),
                                   [4 / 9 - 5 / 9 / 3, 4 / 9 - 5 / 9], atol=1e-6)
        self.assertEqual(list(table.columns), ["threshold", "net_benefit_model", "net_benefit_treat_all",
                                               "net_benefit_treat_none"])   # no interval columns

    def test_decision_curve_hides_thresholds_with_small_groups_and_reads_its_setting(self):
        y, risk = simulated(n=600, seed=6)
        with config.temporary(MIN_CELL=K):
            with self.assertRaises(config.MissingSettingError) as ctx:
                ev.decision_curve(y, risk)
            self.assertIn("DECISION_CURVE_THRESHOLDS", str(ctx.exception))
            with config.temporary(DECISION_CURVE_THRESHOLDS=(0.1, 0.99, 0.01)):
                table = ev.decision_curve(y, risk)
        self.assertAlmostEqual(table["threshold"].iloc[0], 0.1)
        self.assertAlmostEqual(table["threshold"].iloc[-1], 0.99)
        hidden = 0
        for _, row in table.iterrows():
            flagged = int((risk >= row["threshold"]).sum())
            if 0 < flagged < K:   # a flagged group too small to describe
                self.assertEqual(row["net_benefit_model"], so.SUPPRESSED)
                hidden += 1
            elif flagged == 0:   # nobody flagged, so net benefit is 0 and describes no one
                self.assertEqual(row["net_benefit_model"], 0.0)
        self.assertGreater(hidden, 0)

    def test_threshold_table_reads_decision_threshold_and_suppresses(self):
        y, risk = simulated(n=600, seed=7)
        few = float(np.sort(risk)[-3])   # flags exactly 3 rows, fewer than K
        with config.temporary(MIN_CELL=K):
            with self.assertRaises(config.MissingSettingError):
                ev.threshold_table(y, risk)
            with config.temporary(DECISION_THRESHOLD=0.3):
                single = ev.threshold_table(y, risk)
            grid = ev.threshold_table(y, risk, thresholds=[0.2, 0.3, few])
        self.assertEqual(list(single["threshold"]), [0.3])
        self.assertAlmostEqual(single["sensitivity"].iloc[0], ev.compute_metric("sensitivity", y, risk, threshold=0.3),
                               places=4)
        self.assertEqual(grid["sensitivity"].iloc[-1], so.SUPPRESSED)


@needs_deps
class ThresholdBandTests(unittest.TestCase):
    """Shown thresholds are nested groups, so two of them can be subtracted to give the band between them."""

    def test_threshold_table_hides_a_small_band_between_two_rows(self):
        y, risk = one_row_between_two_thresholds()
        table = ev.threshold_table(y, risk, thresholds=[0.30, 0.35], min_cell=K)
        for n, events in bands_rebuilt(table, len(y), int(y.sum())):
            self.assertTrue(band_passes(n, events, K), "a band rebuilt from two shown rows fails MIN_CELL")

    def test_decision_curve_shows_no_failing_band(self):
        y, risk = one_row_between_two_thresholds()
        curve = ev.decision_curve(y, risk, thresholds=[0.30, 0.35], min_cell=K)
        for n, events in bands_between(y, risk, shown_thresholds(curve, "net_benefit_model")):
            self.assertTrue(band_passes(n, events, K), "two shown net benefits cut out a band that fails MIN_CELL")

    def test_a_small_band_beside_empty_bands(self):
        y, risk, grid = a_small_band_beside_empty_bands()
        for table, column in ((ev.threshold_table(y, risk, thresholds=grid, min_cell=K), "sensitivity"),
                              (ev.decision_curve(y, risk, thresholds=grid, min_cell=K), "net_benefit_model")):
            shown = shown_thresholds(table, column)
            self.assertEqual(shown, [0.1, 0.5])   # the small band and its empty neighbours merge
            for n, events in bands_between(y, risk, shown):
                self.assertTrue(band_passes(n, events, K), column)

    def test_random_grids_never_reveal_a_failing_band(self):
        rng = np.random.default_rng(config.derive_seed("test_evaluate_threshold_bands"))
        failing = 0
        for _ in range(120):
            n = int(rng.integers(30, 600))
            k = int(rng.choice([3, 5, 10, 11]))
            y = (rng.random(n) < rng.uniform(0.05, 0.5)).astype(int)
            risk = np.clip(rng.beta(rng.uniform(0.5, 3), rng.uniform(1, 6), n), 1e-6, 1 - 1e-6)
            step = float(rng.choice([0.01, 0.02, 0.05]))
            grid = [round(t, 6) for t in np.arange(step, 0.95, step)]
            for table, column in ((ev.threshold_table(y, risk, thresholds=grid, min_cell=k), "sensitivity"),
                                  (ev.decision_curve(y, risk, thresholds=grid, min_cell=k), "net_benefit_model")):
                failing += sum(not band_passes(m, e, k) for m, e in bands_between(y, risk, shown_thresholds(table, column)))
        self.assertEqual(failing, 0)

    def test_unsorted_and_repeated_thresholds_keep_their_rows(self):
        y, risk, _ = a_small_band_beside_empty_bands()
        order = [0.4, 0.1, 0.4, 0.3, 0.5, 0.2]
        table = ev.threshold_table(y, risk, thresholds=order, min_cell=K)
        self.assertEqual(list(table["threshold"]), order)
        status = {}
        for t, value in zip(table["threshold"], table["sensitivity"]):
            status.setdefault(t, set()).add(value == so.SUPPRESSED)
        self.assertTrue(all(len(s) == 1 for s in status.values()))   # a repeated threshold shows or hides once
        for n, events in bands_between(y, risk, shown_thresholds(table, "sensitivity")):
            self.assertTrue(band_passes(n, events, K))

    def test_end_bands_pass(self):
        # 5 rows below the lowest threshold and 4 from the highest up, so both end rows hide.
        y = np.array([0] * 4 + [1] + [1] * 30 + [0] * 30 + [1] * 2 + [0] * 2)
        risk = np.array([0.02] * 5 + [0.3] * 60 + [0.9] * 4)
        table = ev.threshold_table(y, risk, thresholds=[0.05, 0.5, 0.8], min_cell=K)
        for n, events in bands_rebuilt(table, len(y), int(y.sum())):
            self.assertTrue(band_passes(n, events, K))

    def test_one_threshold_follows_the_two_by_two_rule(self):
        rng = np.random.default_rng(config.derive_seed("test_evaluate_one_threshold"))
        for _ in range(200):
            n = int(rng.integers(5, 120))
            y = (rng.random(n) < rng.uniform(0.05, 0.6)).astype(int)
            risk = np.clip(rng.beta(2, 5, n), 1e-6, 1 - 1e-6)
            t = float(rng.uniform(0.05, 0.9))
            tp, fp, fn, tn = ev._confusion(y, risk, t)
            expected = ev._two_by_two_hidden(int(tp), int(fp), int(fn), int(tn), K)
            table = ev.threshold_table(y, risk, thresholds=[t], min_cell=K)
            self.assertEqual(table["sensitivity"].iloc[0] == so.SUPPRESSED, expected)

    def test_thresholds_outside_the_risks_still_show(self):
        """A threshold that flags no one, or everyone, cuts out no band, so it follows the 2x2 rule alone."""
        y, risk = simulated(n=600, seed=23)
        risk = np.clip(risk, 0.2, 0.7)
        curve = ev.decision_curve(y, risk, thresholds=[0.1, 0.15, 0.8, 0.9], min_cell=K)
        self.assertEqual(shown_thresholds(curve, "net_benefit_model"), [0.1, 0.15, 0.8, 0.9])
        self.assertEqual(list(curve["net_benefit_model"].iloc[2:]), [0.0, 0.0])


@needs_deps
class MetricTableTests(unittest.TestCase):
    def test_counts_metrics_roles_and_intervals(self):
        y, risk = simulated(n=1500, seed=8)
        table = ev.metric_table(y, risk, resamples=60, min_cell=K)
        self.assertTrue(so.is_aggregate(table))
        self.assertEqual(list(table["metric"]), ["rows", "events", "non_events", *ev.DEFAULT_METRICS])
        self.assertEqual(estimate(table, "rows"), len(y))
        roles = dict(zip(table["metric"], table["role"]))
        self.assertEqual(roles["auprc"], "secondary")
        self.assertEqual(roles["brier"], "acceptable")
        self.assertEqual(roles["auroc"], "essential")
        for name in ev.DEFAULT_METRICS:
            row = table[table["metric"] == name].iloc[0]
            self.assertLessEqual(row["ci_low"], row["estimate"] + 1e-4, name)
            self.assertGreaterEqual(row["ci_high"], row["estimate"] - 1e-4, name)
            self.assertEqual(row["resamples_used"], 60)
        self.assertIn("1500", printed(table))   # counts print as whole numbers

    def test_the_benchmark_metric_leads_once_set(self):
        y, risk = simulated(n=600, seed=9)
        with config.temporary(BENCHMARK_METRIC="Average Precision"):
            table = ev.metric_table(y, risk, bootstrap=False, min_cell=K)
        self.assertEqual(table["metric"].iloc[3], "auprc")
        with config.temporary(BENCHMARK_METRIC="F1 score"):
            table = ev.metric_table(y, risk, bootstrap=False, min_cell=K)
        self.assertEqual(table["metric"].iloc[3], "f1")
        self.assertEqual(table["estimate"].iloc[3], ev.NEEDS_THRESHOLD)

    def test_a_set_under_min_cell_is_suppressed_whole(self):
        y = np.r_[np.zeros(40, dtype=int), np.ones(3, dtype=int)]
        risk = np.linspace(0.05, 0.9, len(y))
        table = ev.metric_table(y, risk, resamples=20, min_cell=K)
        self.assertEqual(set(table["estimate"]), {so.SUPPRESSED})
        with self.assertRaises(ev.EvaluationError):
            ev.bootstrap_intervals(y, risk, resamples=20, min_cell=K)

    def test_inputs_are_checked_without_echoing_values(self):
        y, risk = simulated(n=100, seed=10)
        messages = []
        for bad_y, bad_risk in ((y, np.r_[risk[:-1], 1.5]), (y, np.r_[risk[:-1], np.nan]),
                                (np.r_[y[:-1], 2], risk), (y, np.array([SENTINELS[3]] * len(y)))):
            with self.assertRaises(ev.EvaluationError) as ctx:
                ev.metric_table(bad_y, bad_risk, min_cell=K)
            messages.append(str(ctx.exception))
        text = "\n".join(messages)
        for sentinel in SENTINELS + ("1.5",):
            self.assertNotIn(sentinel, text)


@needs_deps
class BootstrapTests(unittest.TestCase):
    def test_groups_are_resampled_whole(self):
        """Duplicating every row inside its group must give exactly the row bootstrap of the originals."""
        y, risk = simulated(n=300, seed=11)
        groups = np.repeat(np.arange(len(y)), 2)
        grouped = ev.bootstrap_intervals(np.repeat(y, 2), np.repeat(risk, 2), groups=groups, resamples=150,
                                         min_cell=K, purpose="test_same")
        originals = ev.bootstrap_intervals(y, risk, resamples=150, min_cell=K, purpose="test_same")
        by_row = ev.bootstrap_intervals(np.repeat(y, 2), np.repeat(risk, 2), resamples=150, min_cell=K,
                                        purpose="test_same")
        for name in ev.DEFAULT_METRICS:
            np.testing.assert_allclose(grouped[name][:2], originals[name][:2], rtol=0, atol=1e-9, err_msg=name)
        width = lambda result: result["auroc"][1] - result["auroc"][0]
        self.assertLess(width(by_row), 0.85 * width(grouped))   # rows as if independent: too narrow

    def test_intervals_for_two_models_on_the_same_rows_are_paired(self):
        y, risk = simulated(n=400, seed=22)
        _, other = simulated(n=400, seed=22, shift=0.5, scale=0.7)
        groups = np.arange(len(y)) // 2
        first = ev.bootstrap_intervals(y, risk, groups=groups, metrics=["event_rate", "brier"], resamples=40,
                                       min_cell=K)
        second = ev.bootstrap_intervals(y, other, groups=groups, metrics=["event_rate", "brier"], resamples=40,
                                        min_cell=K)
        self.assertEqual(first["event_rate"], second["event_rate"])   # the same draws, whatever the model
        self.assertNotEqual(first["brier"], second["brier"])   # Brier, unlike AUROC, sees the shift

    def test_intervals_follow_seed(self):
        y, risk = simulated(n=400, seed=12)
        first = ev.bootstrap_intervals(y, risk, resamples=40, min_cell=K)
        again = ev.bootstrap_intervals(y, risk, resamples=40, min_cell=K)
        self.assertEqual(first, again)
        with config.temporary(SEED=1):
            other = ev.bootstrap_intervals(y, risk, resamples=40, min_cell=K)
        self.assertNotEqual(first["auroc"][:2], other["auroc"][:2])

    def test_cross_validation_tables_give_each_repeat_and_the_spread(self):
        data = fd.make_model_data("heart", seed=13, n=400)
        y = data.y.to_numpy()
        folds = list(RepeatedStratifiedKFold(n_splits=4, n_repeats=2,
                                             random_state=config.derive_seed("test_cv_tables")).split(data.X, y))
        result = models.cross_validate(models.logistic_pipeline, data.X, y, folds)
        tables = ev.cv_metric_tables(result, y, groups=data.groups, resamples=30, min_cell=K)
        per_repeat, across = tables["per_repeat"], tables["across_repeats"]
        self.assertEqual(sorted(set(per_repeat["repeat"])), [1, 2])
        self.assertEqual(list(across.columns), ["metric", "repeats", "mean", "sd", "min", "max"])
        auroc = per_repeat.loc[per_repeat["metric"] == "auroc", "estimate"].astype(float)
        row = across[across["metric"] == "auroc"].iloc[0]
        self.assertAlmostEqual(row["mean"], auroc.mean(), delta=1e-4)
        self.assertLessEqual(row["min"], row["max"])
        self.assertTrue(so.is_aggregate(per_repeat) and so.is_aggregate(across))


@needs_deps
class SubgroupTests(unittest.TestCase):
    def test_small_subgroups_and_their_labels_are_hidden(self):
        y, risk = simulated(n=600, seed=14)
        site = np.where(np.arange(600) % 2 == 0, "north", "south").astype(object)
        site[:3] = SENTINELS[2]
        data = pd.DataFrame({"site": site})
        table = ev.subgroup_table(y, risk, data, "site", resamples=20, min_cell=K)
        text = printed(table)
        self.assertNotIn(SENTINELS[2], text)
        self.assertIn("2 groups suppressed", text)
        visible = table[~table["site"].astype(str).str.contains("suppressed")]
        self.assertEqual(len(visible), 1)
        self.assertTrue(visible["events"].iloc[0] >= K and visible["non_events"].iloc[0] >= K)

    def test_missing_values_form_their_own_group_and_intersections_work(self):
        y, risk = simulated(n=800, seed=15)
        rng = np.random.default_rng(config.derive_seed("test_subgroup_missing"))
        quintile = rng.integers(1, 3, size=len(y)).astype(float)
        quintile[:150] = np.nan
        data = pd.DataFrame({"income_quintile": quintile, "sex": np.where(np.arange(len(y)) % 2, "F", "M")})
        table = ev.subgroup_table(y, risk, data, "income_quintile", bootstrap=False, min_cell=K)
        self.assertEqual(list(table["income_quintile"]), [1.0, 2.0, so.MISSING_LABEL])
        both = ev.subgroup_table(y, risk, data, ["sex", "income_quintile"], bootstrap=False, min_cell=K)
        self.assertEqual(int(both["n"].sum()), len(y))

    def test_identifier_and_text_columns_are_refused(self):
        y, risk = simulated(n=100, seed=16)
        data = pd.DataFrame({"encounter_num": [SENTINELS[0]] * 100, "complaint_text": [SENTINELS[1]] * 100})
        for column in data.columns:
            with self.assertRaises(ev.EvaluationError) as ctx:
                ev.subgroup_table(y, risk, data, column, min_cell=K)
            self.assertNotIn("SENTINEL", str(ctx.exception))

    def test_age_bands_follow_their_setting(self):
        ages = pd.Series([10, 18, 40, 64.9, 65, 100, 101, np.nan])
        with self.assertRaises(config.MissingSettingError):
            ev.age_bands(ages)
        with config.temporary(AGE_BAND_EDGES=(18, 65, 100)):
            labels = list(ev.age_bands(ages))
        self.assertEqual(labels, [ev.OUTSIDE_BANDS, "[18, 65)", "[18, 65)", "[18, 65)", "[65, 100]", "[65, 100]",
                                  ev.OUTSIDE_BANDS, so.MISSING_LABEL])

    def test_subgroup_tables_read_the_track_setting(self):
        y, risk = simulated(n=600, seed=17)
        data = pd.DataFrame({"sex": np.where(np.arange(600) % 2, "F", "M"),
                             "age": np.random.default_rng(1).integers(20, 95, 600)})
        with config.temporary(TRACK="heart", MIN_CELL=K):
            with self.assertRaises(config.MissingSettingError) as ctx:
                ev.subgroup_tables(y, risk, data)
            self.assertIn("HEART_SUBGROUP_COLUMNS", str(ctx.exception))
            with config.temporary(HEART_SUBGROUP_COLUMNS=("sex", "age_band"), AGE_BAND_EDGES=(18, 50, 70, 100)):
                tables = ev.subgroup_tables(y, risk, data, bootstrap=False)
        self.assertEqual(set(tables), {"sex", "age_band"})
        self.assertEqual(set(tables["age_band"]["age_band"]), {"[18, 50)", "[50, 70)", "[70, 100]"})


@needs_deps
class BenchmarkTests(unittest.TestCase):
    def test_metric_names_as_the_organizers_might_write_them(self):
        for text, name in (("AUC", "auroc"), ("ROC AUC", "auroc"), ("c-statistic", "auroc"),
                           ("Average Precision", "auprc"), ("F1-score", "f1"), ("Brier score", "brier"),
                           ("Recall", "sensitivity")):
            self.assertEqual(ev.benchmark_metric_name(text), name, text)
        with self.assertRaises(ev.EvaluationError) as ctx:
            ev.benchmark_metric_name("kappa")
        self.assertIn("auroc", str(ctx.exception))

    def test_the_comparison_reads_pending_settings_and_flags_partitions(self):
        y, risk = simulated(n=800, seed=18)
        with config.temporary(MIN_CELL=K):
            with self.assertRaises(config.MissingSettingError) as ctx:
                ev.benchmark_comparison(y, risk, "validation", resamples=20)
            self.assertIn("BENCHMARK_METRIC", str(ctx.exception))
            with config.temporary(BENCHMARK_METRIC="AUROC", BENCHMARK_VALUE=0.5, BENCHMARK_PARTITION="test"):
                table = ev.benchmark_comparison(y, risk, "validation", resamples=40)
        items = dict(zip(table["item"], table["value"]))
        self.assertEqual(items["computed as"], "auroc")
        self.assertEqual(items["position"], "the interval lies above the benchmark value")
        self.assertIn("organizers hold the test labels", items["note"])
        self.assertAlmostEqual(items["difference (estimate minus benchmark)"], round(items["estimate"] - 0.5, 4))

    def test_position_wording_and_direction(self):
        y, risk = simulated(n=800, seed=19)
        base = dict(groups=None, partition="validation", resamples=40, min_cell=K)
        point = ev.metric_table(y, risk, metrics=["auroc"], bootstrap=False, min_cell=K)
        value = float(estimate(point, "auroc"))
        for bench, expected in ((0.99, "below"), (value, "includes")):
            table = ev.benchmark_comparison(y, risk, "validation", metric="auc", value=bench, **base)
            items = dict(zip(table["item"], table["value"]))
            self.assertIn(expected, items["position"])
            self.assertNotIn("note", items)
        brier = ev.benchmark_comparison(y, risk, "validation", metric="Brier", value=0.1, **base)
        self.assertEqual(dict(zip(brier["item"], brier["value"]))["better values are"], "lower")


@needs_deps
class PrivacyTests(unittest.TestCase):
    def test_no_id_label_or_single_prediction_reaches_any_output(self):
        y, risk = simulated(n=900, seed=20)
        risk = risk.copy()
        risk[0] = 0.0123456789   # one distinctive prediction
        groups = pd.Series([SENTINELS[0] if i < 2 else f"G{i // 2:05d}" for i in range(len(y))])
        rare = np.where(np.arange(len(y)) < 4, SENTINELS[2], np.where(np.arange(len(y)) % 2, "x", "y"))
        data = pd.DataFrame({"category": rare})
        outputs = []
        with config.temporary(MIN_CELL=K, DECISION_CURVE_THRESHOLDS=(0.05, 0.95, 0.05), DECISION_THRESHOLD=0.3,
                              BENCHMARK_METRIC="AUC", BENCHMARK_VALUE=0.7, BENCHMARK_PARTITION="validation"):
            for table in (ev.metric_table(y, risk, groups=groups, resamples=20),
                          ev.calibration_table(y, risk), ev.risk_histogram(y, risk), ev.decision_curve(y, risk),
                          ev.threshold_table(y, risk, thresholds=[0.2, 0.3]),
                          ev.subgroup_table(y, risk, data, "category", groups=groups, resamples=20),
                          ev.benchmark_comparison(y, risk, "validation", groups=groups, resamples=20)):
                outputs.append(printed(table))
            outputs.append(repr(ev.bootstrap_intervals(y, risk, groups=groups, resamples=20)))
        text = "\n".join(outputs)
        for sentinel in SENTINELS:
            self.assertNotIn(sentinel, text)

    def test_unexpected_errors_lose_their_text(self):
        y, risk = simulated(n=100, seed=21)
        data = pd.DataFrame({"category": [[SENTINELS[1]]] * 100})   # unhashable values break the grouping
        with self.assertRaises(so.SafeError) as ctx:
            ev.subgroup_table(y, risk, data, "category", min_cell=K)
        self.assertNotIn(SENTINELS[1], str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
