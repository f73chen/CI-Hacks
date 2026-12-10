"""Fold plans: the organizers' partitions, repeated grouped k-fold, and leave-one-hospital-out.

Status: prep code written before kickoff, as inspiration. It isn't a design decision,
and nothing here is chosen for the team. It builds folds that every model and leakage
check can share, so comparisons run on the same rows.
Tested: on fake data only, in a laptop copy of HDN's package versions (Python 3.10.17,
numpy 1.25.2, pandas 2.2.0, scikit-learn 1.4.0, scipy 1.11.4, statsmodels 0.14.1).

Assumptions, unchecked until confirmed after kickoff:
  * Each row's partition (train, validation, or test) comes from the file it was loaded
    from (pending HDN check).
  * Heart encounter_num names an encounter only within its partition, and the heart data
    has no patient ID. So heart rows are keyed by (partition, encounter_num), and heart
    folds are by encounter (pending HDN check).
  * Diabetes PATIENT_DK names the same patient in every partition, and every partition
    has it (pending HDN check).
  * A heart feature matrix has one row per encounter. A diabetes one has one row per
    prediction point, possibly several per encounter (pending kickoff docs).
  * The organizers hold the test labels, so test rows never enter cross-validation
    (pending kickoff docs).
  * The public GIM docs say year and month were removed, so diabetes training has no
    time order for a forward-in-time fold. The organizers' train-to-validation split is
    the only temporal check (pending HDN check).
  * How the organizers split the heart data (at random, by hospital, or by time) is
    unknown. A forward fold by presentation_time would mirror the test set only if the
    split is by time. No such fold is built here (pending HDN check).

Open choices (settings with no default, in config.py):
  * CV_STRATIFY: whether folds keep the event rate even
  * FOLD_VALIDATION_INTO_CV: whether the organizers' validation set joins cross-validation
    (pending kickoff docs)

Functions:
    cv_folds(y, groups, partition)           the track's cross-validation folds, from config
    grouped_kfold(y, groups)                 seeded repeated k-fold that keeps each group in one fold
    encounter_kfold(y, groups, partition)    heart: RepeatedStratifiedKFold or RepeatedKFold by encounter
    leave_one_hospital_out(hospital)         heart: one fold per hospital, with LeaveOneGroupOut
    official_split(partition)                the organizers' partitions as given: fit on train, score validation
    cv_rows(partition)                       which rows enter cross-validation
    group_keys(groups, partition)            integer keys for grouping, never the IDs themselves
    partition_names(partition)               partition labels, checked against config.PARTITIONS

Every function returns a FoldPlan: (training rows, test rows) pairs by repeat, as row
positions in the feature matrix. plan.splits() yields them, so list(plan.splits(0)) works
as scikit-learn's cv argument. plan.summary(y) gives fold sizes and event counts with
small-cell suppression, never fold membership. A repeat whose split by partition would
hide a cell shows each fold whole instead, since each fold's total can print elsewhere.
Inputs line up with the feature matrix by position, not by pandas index.

The organizers' validation set, side by side (FOLD_VALIDATION_INTO_CV):
  * Kept apart (False). Cross-validation uses train rows only. Scoring the untouched
    validation set once, after every choice is made, gives an estimate that model
    selection hasn't seen. For diabetes, whose public split is by date, it's also the
    only forward-in-time check.
  * Folded in (True). Cross-validation uses train and validation rows, so models see more
    data and fold estimates vary less. Each row keeps its partition label, so results can
    still be split by partition. No untouched set is left for a final check.

Patient-grouped folds estimate performance on new patients. If patients repeat across
the organizers' partitions, the official estimate also includes returning patients, so
the two can differ.

Seeds come from config.derive_seed(), so the same SEED always gives the same folds.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from stage1 import config
from stage1 import safe_output as so

# Whether a track's group IDs name the same unit in every partition is config's
# HEART_GROUP_IDS_SPAN_PARTITIONS and DIABETES_GROUP_IDS_SPAN_PARTITIONS [Docs], pending HDN check.

_KFOLD_PURPOSE = "splits.grouped_kfold"
_ENCOUNTER_PURPOSE = "splits.encounter_kfold"
SPLIT_HIDDEN = "all (split by partition hidden)"   # FoldPlan.summary()'s partition label for a fold shown whole


class SplitError(config.Stage1Error, ValueError):
    """Folds can't be built from these inputs. Messages hold names and counts, never values."""


# ---- the fold plan ----------------------------------------------------------------------

@dataclass(frozen=True, eq=False, repr=False)
class FoldPlan:
    """Folds as (training rows, test rows) pairs, grouped by repeat.

    Rows are positions in the feature matrix. Rows outside every pair, such as test rows
    or an untouched validation set, take no part. team_built is False only for the
    organizers' own split, where overlap checks report and never stop. partition keeps
    each row's partition name, so results can be split by partition later.
    """
    name: str
    n_rows: int
    repeats: tuple
    fold_labels: tuple
    team_built: bool
    track: Any = None
    partition: Any = None
    notes: tuple = ()

    @property
    def n_repeats(self):
        return len(self.repeats)

    @property
    def n_folds(self):
        return len(self.fold_labels)

    def splits(self, repeat=None):
        """Yield (training rows, test rows) for one repeat, or for every repeat in order."""
        chosen = range(self.n_repeats) if repeat is None else [self._repeat_index(repeat)]
        for r in chosen:
            yield from self.repeats[r]

    def __iter__(self):
        """Every (training rows, test rows) pair, repeat by repeat, so a plan works as cv=plan."""
        return self.splits()

    def test_folds(self, repeat=0):
        """Each row's test fold number in one repeat, or -1 for rows that are never tested."""
        out = np.full(self.n_rows, -1, dtype=np.int64)
        for fold, (_, test) in enumerate(self.repeats[self._repeat_index(repeat)]):
            out[test] = fold
        return out

    def rows(self):
        """A boolean mask of the rows this plan uses, for training or testing."""
        used = np.zeros(self.n_rows, dtype=bool)
        for train, test in self.splits():
            used[train] = True
            used[test] = True
        return used

    def summary(self, y=None, min_cell=None):
        """Test rows and events per fold (and per partition when known), with suppression.

        Training counts aren't shown, since a fold's training count is the total minus
        its test count. Fold membership is never shown. Needs MIN_CELL, or min_cell.
        Each fold's test rows and events can print elsewhere too, as in the models' fold
        table. So when splitting a repeat's folds by partition would hide a cell, that
        repeat shows each fold whole, with SPLIT_HIDDEN as its partition, since a hidden
        cell would otherwise be its fold's total minus the cells shown.
        """
        labels = None if y is None else _binary_labels(y, np.flatnonzero(self.rows()), self.n_rows)
        label_columns = ["fold"] + (["partition"] if self.partition is not None else [])
        frames = []
        for r, repeat in enumerate(self.repeats, start=1):
            records = self._fold_records(repeat, labels, by_partition=self.partition is not None)
            if self.partition is not None and self._splits_a_fold(repeat):
                hide = so.suppress_rows([record["n"] for record in records],
                                        None if labels is None else [record["events"] for record in records], min_cell)
                if hide.any():
                    records = self._fold_records(repeat, labels, by_partition=False)
            table = so.suppress_table(pd.DataFrame(records), label_columns, n="n",
                                      events=None if labels is None else "events", min_cell=min_cell)
            table.insert(0, "repeat", r)
            frames.append(table)
        return so.mark_aggregate(pd.concat(frames, ignore_index=True))

    def _fold_records(self, repeat, labels, by_partition):
        """One record of test rows (and events) per fold, or per fold and partition."""
        records = []
        for fold_label, (_, test) in zip(self.fold_labels, repeat):
            if by_partition:
                parts = [(name, test[self.partition[test] == name]) for name in _ordered_partitions(self.partition[test])]
            else:
                parts = [("" if self.partition is None else SPLIT_HIDDEN, test)]
            for name, rows in parts:
                record = {"fold": fold_label}
                if self.partition is not None:
                    record["partition"] = name
                record["n"] = int(len(rows))
                if labels is not None:
                    record["events"] = int(labels[rows].sum())
                records.append(record)
        return records

    def _splits_a_fold(self, repeat):
        """True when some fold of the repeat tests rows from more than one partition."""
        return any(len(_ordered_partitions(self.partition[test])) > 1 for _, test in repeat)

    def __repr__(self):
        side = "team-built" if self.team_built else "the organizers' split"
        repeats = "1 repeat" if self.n_repeats == 1 else f"{self.n_repeats} repeats"
        folds = "1 fold" if self.n_folds == 1 else f"{self.n_folds} folds"
        return f"FoldPlan({self.name}: {repeats} of {folds}, {side})"

    def _repeat_index(self, repeat):
        if not (isinstance(repeat, (int, np.integer)) and 0 <= repeat < self.n_repeats):
            raise SplitError(f"repeat must be a whole number from 0 to {self.n_repeats - 1}.")
        return int(repeat)


# ---- building folds ---------------------------------------------------------------------

def cv_folds(y, groups, partition, *, track=None, fold_validation=None, n_folds=None, repeats=None,
             stratify=None):
    """The track's cross-validation folds, built from config.

    Rows come from cv_rows(). Heart folds are by encounter (encounter_kfold). Diabetes
    folds keep each patient in one fold (grouped_kfold). CV_FOLDS, CV_REPEATS, CV_STRATIFY,
    and FOLD_VALIDATION_INTO_CV fill any argument left as None.
    """
    chosen = config.track_name(track)
    rows = cv_rows(partition, fold_validation)
    if chosen == "heart":
        return encounter_kfold(y, groups, partition, rows=rows, n_folds=n_folds, repeats=repeats,
                               stratify=stratify)
    return grouped_kfold(y, groups, partition=partition, rows=rows, n_folds=n_folds, repeats=repeats,
                         stratify=stratify, track=chosen)


def cv_rows(partition, fold_validation=None):
    """A boolean mask of rows that enter cross-validation.

    Train rows always do. Validation rows do when FOLD_VALIDATION_INTO_CV is True (or
    fold_validation=True). Test rows never do.
    """
    use = config.require("FOLD_VALIDATION_INTO_CV") if fold_validation is None else fold_validation
    if not isinstance(use, bool):
        raise SplitError("fold_validation must be True or False.")
    names = ("train", "validation") if use else ("train",)
    return np.isin(partition_names(partition), names)


def grouped_kfold(y, groups, *, partition=None, rows=None, n_folds=None, repeats=None, stratify=None,
                  track=None, span_partitions=None, purpose=_KFOLD_PURPOSE):
    """Seeded repeated k-fold in which every group sits in exactly one test fold per repeat.

    scikit-learn 1.4 has no repeated grouped splitter. GroupKFold takes no seed, so its
    repeats would all match. Here each repeat shuffles the groups with its own seed,
    derive_seed(f"{purpose}.repeat_{r}"). With stratify, groups with any event and groups
    with none are dealt out separately, so each fold gets a similar share of both. Within
    each set, groups go largest first (ties in shuffled order), each to the fold holding
    the fewest rows of that set so far. That keeps each set's rows per fold within one
    group's size of each other.

    y: 0/1 labels (it may be None when stratify is False). groups: the patient (or other
    group) ID per row. rows: which rows take part, as a boolean mask or positions.
    """
    k, n_repeats = _fold_counts(n_folds, repeats)
    use_stratify = config.require("CV_STRATIFY") if stratify is None else stratify
    if not isinstance(use_stratify, bool):
        raise SplitError("stratify must be True or False.")
    n = _length(groups)
    positions = _positions(rows, n)
    keys = group_keys(groups, partition, track=track, span_partitions=span_partitions)[positions]
    labels = None
    if y is not None or use_stratify:
        if y is None:
            raise SplitError("Stratified folds need y.")
        labels = _binary_labels(y, positions, n)[positions].astype(np.int64)
    codes, uniques = pd.factorize(keys)
    n_groups = len(uniques)
    if n_groups < k:
        raise SplitError(f"There are fewer groups than folds ({k}), so some folds would be empty.")
    sizes = np.bincount(codes, minlength=n_groups)
    if use_stratify:
        strata = (np.bincount(codes, weights=labels, minlength=n_groups) > 0).astype(np.int64)
    else:
        strata = np.zeros(n_groups, dtype=np.int64)
    notes = []
    if use_stratify and min(int(strata.sum()), int(n_groups - strata.sum())) < k:
        notes.append("Fewer groups with an event, or with none, than folds, so some folds lack one outcome.")
    plan_repeats = []
    for r in range(n_repeats):
        fold_of_group = _deal_groups(sizes, strata, k, config.rng(f"{purpose}.repeat_{r}"))
        fold_of_row = fold_of_group[codes]
        plan_repeats.append(tuple((_frozen(positions[fold_of_row != f]), _frozen(positions[fold_of_row == f]))
                                  for f in range(k)))
    return FoldPlan("grouped_kfold", n, tuple(plan_repeats), tuple(f"fold {f + 1}" for f in range(k)), True,
                    _track_or_none(track), _partition_or_none(partition, n), tuple(notes))


def encounter_kfold(y, groups, partition=None, *, rows=None, n_folds=None, repeats=None, stratify=None,
                    purpose=_ENCOUNTER_PURPOSE):
    """Heart folds by encounter: RepeatedStratifiedKFold, or RepeatedKFold without stratify.

    The heart data has no patient ID, so each encounter is its own group. That needs one
    row per (partition, encounter_num), which is checked first. The seed is
    derive_seed(purpose), so repeats differ and reruns repeat.
    """
    from sklearn.model_selection import RepeatedKFold, RepeatedStratifiedKFold

    k, n_repeats = _fold_counts(n_folds, repeats)
    use_stratify = config.require("CV_STRATIFY") if stratify is None else stratify
    if not isinstance(use_stratify, bool):
        raise SplitError("stratify must be True or False.")
    n = _length(groups)
    positions = _positions(rows, n)
    keys = group_keys(groups, partition, span_partitions=False)[positions]
    if len(pd.unique(keys)) < len(keys):
        raise SplitError("Some encounters have more than one row, but encounter_kfold expects one row per "
                         "encounter. grouped_kfold keeps an encounter's rows together. If rows come from more "
                         "than one partition, pass partition, since encounter_num holds only within one.")
    if len(positions) < k:
        raise SplitError(f"There are fewer rows than folds ({k}).")
    labels = _binary_labels(y, positions, n)[positions].astype(np.int64)
    if use_stratify and min(int(labels.sum()), int(len(labels) - labels.sum())) < k:
        raise SplitError(f"Stratified folds need at least {k} events and {k} non-events, one per fold.")
    seed = config.derive_seed(purpose)
    splitter = (RepeatedStratifiedKFold if use_stratify else RepeatedKFold)(
        n_splits=k, n_repeats=n_repeats, random_state=seed)
    with so.safe_errors("building encounter folds"):
        pairs = list(splitter.split(np.zeros((len(positions), 1)), labels))
    plan_repeats = tuple(
        tuple((_frozen(positions[train]), _frozen(positions[test])) for train, test in pairs[r * k:(r + 1) * k])
        for r in range(n_repeats))
    return FoldPlan("encounter_kfold", n, plan_repeats, tuple(f"fold {f + 1}" for f in range(k)), True, "heart",
                    _partition_or_none(partition, n))


def leave_one_hospital_out(hospital, *, rows=None, partition=None):
    """Heart folds that each hold out one hospital, with scikit-learn's LeaveOneGroupOut.

    GIM is a single hospital, so this applies to heart only. A hospital with no rows
    among the chosen rows gets no fold. Encounters sit in one hospital each, so no
    encounter spans folds.
    """
    from sklearn.model_selection import LeaveOneGroupOut

    values = pd.Series(np.asarray(hospital, dtype=object))
    n = len(values)
    positions = _positions(rows, n)
    chosen = values.iloc[positions]
    if chosen.isna().any():
        raise SplitError("hospital has missing values among the chosen rows. Every row needs a hospital.")
    codes, uniques = pd.factorize(chosen, sort=True)
    if len(uniques) < 2:
        raise SplitError("Leave-one-hospital-out needs at least two hospitals among the chosen rows.")
    labels = tuple(f"hospital {_level_text(level)}" for level in uniques)
    pairs = list(LeaveOneGroupOut().split(np.zeros((len(positions), 1)), groups=codes))
    plan = tuple((_frozen(positions[train]), _frozen(positions[test])) for train, test in pairs)
    return FoldPlan("leave_one_hospital_out", n, (plan,), labels, True, "heart", _partition_or_none(partition, n),
                    ("Each fold tests a hospital the model never saw in training.",))


def official_split(partition, *, fit_on=("train",), evaluate_on="validation"):
    """The organizers' partitions as given: fit on fit_on rows, score evaluate_on rows.

    team_built is False, so overlap checks report patients shared between the partitions
    instead of stopping. The team can't change this split.
    """
    names = partition_names(partition)
    fit = (fit_on,) if isinstance(fit_on, str) else tuple(fit_on)
    for name in fit + (evaluate_on,):
        if name not in config.PARTITIONS:
            raise SplitError(f"Partitions are named {', '.join(config.PARTITIONS)}.")
    if evaluate_on in fit:
        raise SplitError("The partition that's scored can't also be fitted on.")
    train, test = np.flatnonzero(np.isin(names, fit)), np.flatnonzero(names == evaluate_on)
    if len(train) == 0 or len(test) == 0:
        raise SplitError("Both sides of the official split need rows.")
    return FoldPlan("official_split", len(names), (((_frozen(train), _frozen(test)),),), (evaluate_on,), False,
                    None, names, ("The organizers' partitions as given. Overlap here is reported, not stopped.",))


def group_keys(groups, partition=None, *, track=None, span_partitions=None):
    """One integer key per row, for grouping. The IDs themselves never leave this function.

    When a track's IDs hold only within a partition (heart), the key is (partition, ID),
    so the same encounter_num in two partitions stays two encounters. Without partition,
    every row is taken to come from one partition. span_partitions overrides the track's
    GROUP_IDS_SPAN_PARTITIONS setting.
    """
    values = pd.Series(np.asarray(groups, dtype=object))
    if values.isna().any():
        raise SplitError("groups has missing values. Every row needs a group ID.")
    if span_partitions is None:
        span_partitions = config.track_setting("GROUP_IDS_SPAN_PARTITIONS", track)
    if span_partitions or partition is None:
        return pd.factorize(values)[0].astype(np.int64)
    names = partition_names(partition)
    if len(names) != len(values):
        raise SplitError("partition and groups have different lengths.")
    pairs = pd.MultiIndex.from_arrays([names, values.to_numpy()])
    return pd.factorize(pairs)[0].astype(np.int64)


# ---- helpers ----------------------------------------------------------------------------

def _deal_groups(sizes, strata, k, rng):
    """Fold number per group: within each stratum, largest groups first, each to its lightest fold."""
    fold_of = np.empty(len(sizes), dtype=np.int64)
    total = [0] * k
    for stratum in sorted(np.unique(strata), key=lambda s: int((strata == s).sum())):   # rarer stratum first
        members = np.flatnonzero(strata == stratum)
        members = members[rng.permutation(len(members))]
        members = members[np.argsort(-sizes[members], kind="stable")]
        load = [0] * k
        for group, size in zip(members.tolist(), sizes[members].tolist()):
            # the fold with the fewest rows of this stratum, then the fewest rows overall, then the lowest number
            fold = min(range(k), key=lambda f: (load[f], total[f], f))
            fold_of[group] = fold
            load[fold] += size
            total[fold] += size
    return fold_of


def _fold_counts(n_folds, repeats):
    k = config.require("CV_FOLDS") if n_folds is None else n_folds
    r = config.require("CV_REPEATS") if repeats is None else repeats
    if not (isinstance(k, (int, np.integer)) and not isinstance(k, bool) and k >= 2):
        raise SplitError("n_folds must be a whole number of at least 2.")
    if not (isinstance(r, (int, np.integer)) and not isinstance(r, bool) and r >= 1):
        raise SplitError("repeats must be a whole number of at least 1.")
    return int(k), int(r)


def _binary_labels(y, positions, n):
    """y as floats, checked to be 0 or 1 on the given rows. Other rows may hold anything."""
    values = pd.Series(np.asarray(y, dtype=object))
    if len(values) != n:
        raise SplitError("y and groups have different lengths.")
    raw = values.iloc[positions]
    if raw.isna().any():
        raise SplitError("y is missing for some rows that take part. Test rows have no labels, so leave them "
                         "out, for example with cv_rows().")
    chosen = pd.to_numeric(raw, errors="coerce")
    if chosen.isna().any() or not chosen.isin([0, 1]).all():
        raise SplitError("y must hold only 0 and 1 for the rows that take part.")
    out = np.full(n, np.nan)
    out[positions] = chosen.to_numpy(dtype=float)
    return out


def _positions(rows, n):
    if rows is None:
        return np.arange(n, dtype=np.int64)
    arr = np.asarray(rows)
    if arr.dtype == bool:
        if arr.shape != (n,):
            raise SplitError("A boolean rows mask needs one entry per row.")
        return np.flatnonzero(arr).astype(np.int64)
    if arr.ndim != 1 or not np.issubdtype(arr.dtype, np.integer):
        raise SplitError("rows must be a boolean mask or whole-number row positions.")
    if arr.size and (arr.min() < 0 or arr.max() >= n):
        raise SplitError("rows holds positions outside the data.")
    if len(np.unique(arr)) != len(arr):
        raise SplitError("rows lists some positions twice.")
    return np.sort(arr).astype(np.int64)


def _length(values):
    try:
        return len(values)
    except TypeError:
        raise SplitError("groups must be a list, array, or Series with one entry per row.") from None


def partition_names(partition):
    """Partition names as a text array, checked to be among config.PARTITIONS."""
    names = pd.Series(np.asarray(partition, dtype=object)).astype(str).to_numpy()
    unknown = sorted(set(names) - set(config.PARTITIONS))
    if unknown:
        raise SplitError(f"partition must hold only {', '.join(config.PARTITIONS)}.")
    return names


def _partition_or_none(partition, n):
    if partition is None:
        return None
    names = partition_names(partition)
    if len(names) != n:
        raise SplitError("partition and groups have different lengths.")
    names.flags.writeable = False
    return names


def _ordered_partitions(names):
    present = set(names)
    return [p for p in config.PARTITIONS if p in present]


def _track_or_none(track):
    if track is None:
        return config.get("TRACK")
    return config.track_name(track)


def _frozen(positions):
    arr = np.asarray(positions, dtype=np.int64)
    arr.flags.writeable = False
    return arr


def _level_text(level):
    if isinstance(level, (float, np.floating)) and float(level).is_integer():
        return str(int(level))
    return str(level)
