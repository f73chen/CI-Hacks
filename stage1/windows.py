"""Time windows: which rows of each table count as known at each prediction point.

Status: prep code written before kickoff, as inspiration. It isn't a design decision,
and nothing here is chosen for the team. It tries window rules out on fake data, so edge
cases such as missing result times and rows exactly at a window's end show up early.
Tested: on fake data only, in a laptop copy of HDN's package versions (Python 3.10.17,
numpy 1.25.2, pandas 2.2.0, scikit-learn 1.4.0, scipy 1.11.4, statsmodels 0.14.1).

Assumptions, unchecked until confirmed after kickoff:
  * Heart times are UTC, and one explicit format parses each time column. Explore's parse
    check informs HEART_TIMESTAMP_FORMAT (pending HDN check).
  * result_available_time holds times like the other heart time columns, though the
    overview gives it no type (pending HDN check).
  * The heart window runs from presentation_time minus the lookback to six hours after
    presentation_time, and its start counts as inside (pending kickoff docs).
  * The heart prediction is made at the window's end, so any row inside the window may
    feed a feature (pending kickoff docs).
  * Comorbidities, admission reasons, and the presenting complaint describe the encounter
    at presentation. They have no time column, so included ones pass through unfiltered
    (pending kickoff docs).
  * The ECG table holds one ECG per encounter, as its key says. If it holds more, each one
    inside the window is kept, and the report notes it (pending HDN check).
  * encounter_num values can repeat across partitions, so rows join on the partition and
    encounter_num together (pending HDN check).
  * Diabetes times are numbers of hours since GIM admission, and negative hours come from
    before the ward (pending HDN check).
  * The raw GIM numeric time may be the collection time, so DIABETES_LAB_LAG_HOURS delays
    when a value counts as known (pending organizers).
  * Every diabetes encounter gets a point at each index hour, even after its stay ended,
    since the public docs give no discharge time outside the outcome columns. Passing a
    points table changes that (pending kickoff docs).
  * Times are recorded no finer than a few microseconds, so an offset within EDGE_HOURS
    (1e-9 h, 3.6 microseconds) of a window edge counts as on the edge. Hours in decimals
    or minutes aren't exact in binary, and this keeps rounding from moving a row across
    an edge (pending HDN check).

Open choices (settings with no default, in config.py):
  * TRACK: which dataset, when window_tables() isn't given a track
  * MIN_CELL: the smallest count the report may show (pending organizers)
  * HEART_TIMESTAMP_FORMAT: how heart time text is parsed (pending HDN check)
  * WINDOW_END_INCLUSIVE: whether a row exactly at a window's end counts (pending kickoff docs)
  * MISSING_RESULT_TIME_RULE: drop labs with no usable result time, or use their collection_time
  * HEART_INCLUDE_TABLES: include or exclude each heart table, untimed ones and imaging too
  * DIABETES_INCLUDE_TABLES: include or exclude each diabetes table
  * DIABETES_INDEX_HOURS: the diabetes prediction times (pending kickoff docs)
  * DIABETES_LOOKBACK_HOURS: how far back each diabetes window reaches (pending kickoff docs)
  * DIABETES_ALLOW_NEGATIVE_TIMES: whether rows from before GIM admission count (pending
    kickoff docs)
  * DIABETES_LAB_LAG_HOURS: the delay before a raw numeric value counts as known (pending
    organizers)

How to use:
    from stage1 import windows
    windowed = windows.window_tables(tables)   # tables as loaded, with the partition column
    windows.print_report(windowed)             # suppressed counts only
    sources = windows.window_sources(windowed) # for leakage_checks.check_outside_window()

What window_tables() returns, a Windowed object:
    points   One row per prediction point. Heart has one per encounter (point 0), from
             presentation_time. Diabetes has one per encounter and index hour.
    tables   Each included table. Timed rows are kept only inside their point's window,
             and they gain point, point_row, and hours_from_index columns. Kept labs
             also gain time_source, the column that placed them. Untimed rows gain
             encounter_row. Rows that match no encounter are dropped and counted.
    report   The counts behind report_tables(). Show them only through report_tables()
             or print_report(), which suppress small counts.

Window rules. Heart: a row counts when presentation_time - lookback <= its time <=
presentation_time + HEART_WINDOW_HOURS, with "<" at the end when WINDOW_END_INCLUSIVE is
False. Labs use LAB_TIME_COLUMN, and MISSING_RESULT_TIME_RULE decides labs whose result
time is missing or won't parse. Diabetes: for a point at index hour h, a row at hour t
counts when t - h >= -DIABETES_LOOKBACK_HOURS and t - h + lag <= 0 ("<" when the end is
exclusive). lag is DIABETES_LAB_LAG_HOURS for the tables in DIABETES_LAGGED_TABLES
(numeric_variables as provided), and 0 for other tables.
So the lookback applies to when a value was measured, and the lag to when it was known.
A row before hour 0 counts only when DIABETES_ALLOW_NEGATIVE_TIMES is True.
Edges: before_start() and after_end() make every edge comparison, here, in
leakage_checks.check_outside_window(), and in explore's window status. An offset within
EDGE_HOURS of an edge counts as on it, so rounding in hour values (23.7 - 24 + 0.3 isn't
exactly 0) can't move a row across an edge.

Nothing here prints values, IDs, times, or text. Errors name settings, tables, columns,
and counts, and counts below MIN_CELL show as "fewer than MIN_CELL".
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from pandas.api.types import infer_dtype

from stage1 import config, safe_output as so

POINT_COLUMN = "point"                  # which prediction point of an encounter: 0, 1, ...
POINT_ROW = "point_row"                 # the row of the point in Windowed.points
ENCOUNTER_ROW = "encounter_row"         # the row of the encounter in the encounters table
HOURS_FROM_INDEX = "hours_from_index"   # a row's time minus its point's index time, in hours
INDEX_TIME = "index_time"               # heart: presentation_time, parsed as UTC
INDEX_HOURS = "index_hours"             # diabetes: the prediction time, in hours since admission
WINDOW_START = "window_start_hours"     # window edges in hours from the index time
WINDOW_END = "window_end_hours"
TIME_SOURCE = "time_source"             # labs: which time column placed the row
PREPROCESSED_TABLES = ("numeric_timeseries_8hr", "clinical_orders_on_off_timeseries_8hr",
                       "medication_admin_8hr")
WINDOW_PARTS = ("inside", "before_start", "after_end", "not_yet_known", "negative_time",
                "no_usable_time", "dropped_no_result_time", "no_point", "no_index", "no_encounter",
                "kept")
LAB_TIME_PARTS = ("inside_by_both", "inside_by_result_only", "inside_by_collection_only",
                  "outside_by_both", "no_result_time_collection_inside",
                  "no_result_time_collection_outside", "no_collection_time")
_PART = config.PARTITION_COLUMN
_HOUR = np.timedelta64(3_600_000_000_000, "ns")
EDGE_HOURS = 1e-9   # offsets this close to a window edge count as on it (3.6 microseconds)
# A time of day followed by Z or an offset, such as 08:15:00Z, 08:15+02:00, or T081500-0500.
_ZONE_SUFFIX = r"(?:\d{2}:\d{2}(?::\d{2})?|T\d{4}(?:\d{2})?)(?:[.,]\d+)?\s*(?:[zZ]|[+-]\d{2}(?::?\d{2})?)\s*$"


class WindowError(config.Stage1Error, ValueError):
    """A window rule can't be applied. Messages hold names and counts, never data values."""


@dataclass(repr=False)
class Windowed:
    """Windowed tables for one track. See the module docstring for each field."""
    track: str
    points: pd.DataFrame
    tables: dict
    report: dict
    settings: dict
    time_columns: dict = field(default_factory=dict)
    lags: dict = field(default_factory=dict)
    notes: list = field(default_factory=list)

    def __repr__(self):
        shapes = ", ".join(f"{name} {frame.shape[0]} x {frame.shape[1]}" for name, frame in self.tables.items())
        return (f"Windowed({self.track}, {len(self.points)} points, tables: {shapes or 'none'}). "
                "Use windows.print_report() to see its counts.")


# ---- entry points -------------------------------------------------------------------

def window_tables(tables, track=None, points=None):
    """Window every included table for the track (TRACK by default). See the module docstring."""
    chosen = config.track_name(track)
    if chosen == "heart":
        if points is not None:
            raise WindowError("Heart points come from presentation_time, so points= applies to diabetes only.")
        return window_heart(tables)
    return window_diabetes(tables, points=points)


@so.safe_errors("window heart tables")
def window_heart(tables):
    """Keep heart rows inside the window after presentation_time. Returns a Windowed object."""
    _check_table_dict(tables)
    timed_columns = dict(config.require("HEART_TIME_COLUMNS"))
    timed = set(timed_columns) | {"labs"}
    maybe = _maybe_included("HEART_INCLUDE_TABLES")
    requests = [("HEART_INCLUDE_TABLES", None), ("HEART_TIMESTAMP_FORMAT", None)]
    if maybe & timed:
        requests.append(("WINDOW_END_INCLUSIVE", None))
    if "labs" in maybe:
        requests.append(("LAB_TIME_COLUMN", None))
        if config.get("LAB_TIME_COLUMN") == "result_available_time":
            requests.append(("MISSING_RESULT_TIME_RULE", None))
    values = require_all(requests)
    include = {t: bool(v) for t, v in values["HEART_INCLUDE_TABLES"].items()}
    time_format = values["HEART_TIMESTAMP_FORMAT"]
    inclusive = values.get("WINDOW_END_INCLUSIVE")
    lab_column = values.get("LAB_TIME_COLUMN")
    rule = values.get("MISSING_RESULT_TIME_RULE")
    window_hours = float(config.require("HEART_WINDOW_HOURS"))
    lookback = float(config.require("HEART_WINDOW_LOOKBACK_HOURS"))
    enc_col = config.require("HEART_ENCOUNTER_COLUMN")
    index_col = config.require("HEART_INDEX_TIME_COLUMN")
    hospital_col = config.require("HEART_HOSPITAL_COLUMN")
    untimed = set(config.require("HEART_UNTIMED_TABLES"))
    _check_included_tables_exist(tables, include, "HEART_INCLUDE_TABLES")
    unknown = [t for t, on in include.items() if on and t not in timed | untimed | {"encounters"}]
    if unknown:
        raise WindowError(f"No window rule covers {', '.join(unknown)}. Add it to HEART_TIME_COLUMNS "
                          "or HEART_UNTIMED_TABLES.")

    encounters, keys = _encounters(tables, enc_col, [index_col])
    index, index_counts = parse_times(encounters[index_col], time_format)
    points = encounters[[_PART, enc_col]].reset_index(drop=True)
    points[POINT_COLUMN] = 0
    if hospital_col in encounters.columns:
        points[hospital_col] = encounters[hospital_col].reset_index(drop=True)
    points[ENCOUNTER_ROW] = np.arange(len(points), dtype=np.int64)
    points[INDEX_TIME] = index.reset_index(drop=True)
    points[WINDOW_START] = -lookback
    points[WINDOW_END] = window_hours

    report = {"points": {"with_index_time": int(index.notna().sum()),
                         "without_index_time": int(index.isna().sum())},
              "parse": {("encounters", index_col): index_counts}, "windows": {}}
    out, time_columns, notes = {}, {}, []
    index_ns = _utc_ns(points[INDEX_TIME])
    edges = (lookback, window_hours, inclusive)
    for table, on in include.items():
        if not on:
            continue
        frame = tables[table]
        if table == "encounters":
            out[table] = _pass_through(encounters, table, keys, report, enc_col)
            continue
        _check_columns(frame, table, [_PART, enc_col])
        _check_ids(frame, table, enc_col)
        if table in untimed:
            out[table] = _pass_through(frame, table, keys, report, enc_col)
            continue
        codes = keys.codes(frame)
        if table == "labs":
            times, source, dropped, parsed = _lab_times(frame, time_format, lab_column, rule, report)
            time_columns[table] = lab_column
        else:
            column = timed_columns[table]
            _check_columns(frame, table, [column])
            times, report["parse"][(table, column)] = parse_times(frame[column], time_format)
            source, dropped, parsed = None, np.zeros(len(frame), dtype=bool), {}
            time_columns[table] = column
        kept, parts, rows = _window_heart_rows(frame, codes, index_ns, times, dropped, edges)
        if table == "labs":
            kept[TIME_SOURCE] = source[rows]
            if len(parsed) == 2:
                report["lab_times"] = _lab_time_choice(parsed, codes, index_ns, edges)
        else:
            parts.pop("dropped_no_result_time")
        report["windows"][table] = parts
        out[table] = kept
        _note_repeats(kept, table, notes, (config.get("HEART_SCHEMA") or {}).get(table, {}).get("key"), enc_col)
    ignored = sorted(t for t in tables if t not in include)
    if ignored:
        notes.append(f"Tables not in HEART_INCLUDE_TABLES were not windowed: {', '.join(ignored)}.")
    settings = config.current_values(["HEART_TIMESTAMP_FORMAT", "HEART_INDEX_TIME_COLUMN", "HEART_WINDOW_HOURS",
                                      "HEART_WINDOW_LOOKBACK_HOURS", "WINDOW_END_INCLUSIVE", "LAB_TIME_COLUMN",
                                      "MISSING_RESULT_TIME_RULE", "HEART_TIME_COLUMNS", "HEART_INCLUDE_TABLES"])
    return Windowed("heart", points, out, report, settings, time_columns, {t: 0.0 for t in time_columns}, notes)


@so.safe_errors("window diabetes tables")
def window_diabetes(tables, points=None):
    """Keep diabetes rows inside each prediction point's window. Returns a Windowed object.

    points: optional table of prediction points with the partition, ENCOUNTER_NUM, point,
    and index_hours columns. By default, every encounter gets one point per entry of
    DIABETES_INDEX_HOURS.
    """
    _check_table_dict(tables)
    timed_columns = dict(config.require("DIABETES_TIME_COLUMNS"))
    lagged = set(config.require("DIABETES_LAGGED_TABLES"))
    maybe = _maybe_included("DIABETES_INCLUDE_TABLES")
    requests = [("DIABETES_INCLUDE_TABLES", None)]
    if points is None:
        requests.append(("DIABETES_INDEX_HOURS", None))
    if maybe & set(timed_columns):
        requests += [("WINDOW_END_INCLUSIVE", None), ("DIABETES_LOOKBACK_HOURS", None),
                     ("DIABETES_ALLOW_NEGATIVE_TIMES", None)]
    if maybe & lagged:
        requests.append(("DIABETES_LAB_LAG_HOURS", None))
    values = require_all(requests)
    include = {t: bool(v) for t, v in values["DIABETES_INCLUDE_TABLES"].items()}
    preprocessed = [t for t in PREPROCESSED_TABLES if include.get(t)]
    if preprocessed:
        raise WindowError(f"Windows for the pre-processed 8-hour tables aren't built: {', '.join(preprocessed)}. "
                          "How their windows are numbered is pending HDN check, and whether they were normalized "
                          "across partitions is pending organizers. Set their DIABETES_INCLUDE_TABLES entries to "
                          "False, or add a rule for them here.")
    enc_col = config.require("DIABETES_ENCOUNTER_COLUMN")
    group_col = config.require("DIABETES_GROUP_COLUMN")
    untimed = set(config.require("DIABETES_UNTIMED_TABLES"))
    _check_included_tables_exist(tables, include, "DIABETES_INCLUDE_TABLES")
    unknown = [t for t, on in include.items() if on and t not in set(timed_columns) | untimed]
    if unknown:
        raise WindowError(f"No window rule covers {', '.join(unknown)}. Add it to DIABETES_TIME_COLUMNS "
                          "or DIABETES_UNTIMED_TABLES.")
    inclusive = values.get("WINDOW_END_INCLUSIVE")
    lookback = values.get("DIABETES_LOOKBACK_HOURS")
    allow_negative = values.get("DIABETES_ALLOW_NEGATIVE_TIMES")
    numeric_lag = values.get("DIABETES_LAB_LAG_HOURS")

    encounters, keys = _encounters(tables, enc_col, [group_col])
    if points is None:
        points = diabetes_points(encounters, values["DIABETES_INDEX_HOURS"])
    else:
        points = _check_points(points, encounters, keys, enc_col, group_col)
    points[WINDOW_START] = np.nan if lookback is None else -float(lookback)
    points[WINDOW_END] = 0.0

    report = {"points": {"points": len(points)}, "parse": {}, "windows": {}}
    out, time_columns, lags, notes = {}, {}, {}, []
    for table, on in include.items():
        if not on:
            continue
        frame = tables[table]
        if table == "encounters":
            out[table] = _pass_through(encounters, table, keys, report, enc_col)
            continue
        _check_columns(frame, table, [_PART, enc_col])
        _check_ids(frame, table, enc_col)
        if table in untimed:
            out[table] = _pass_through(frame, table, keys, report, enc_col)
            continue
        column = timed_columns[table]
        _check_columns(frame, table, [column])
        hours, counts = numeric_times(frame[column])
        report["parse"][(table, column)] = counts
        lag = float(numeric_lag) if table in lagged else 0.0
        kept, parts = _window_diabetes_rows(frame, keys.codes(frame), points, hours, float(lookback), lag,
                                            inclusive, allow_negative, len(encounters))
        report["windows"][table] = parts
        out[table] = kept
        time_columns[table], lags[table] = column, lag
    if allow_negative is False and include.get("baseline"):
        notes.append("DIABETES_ALLOW_NEGATIVE_TIMES is False, but baseline is included. The public docs say "
                     "baseline holds values from before GIM admission.")
    ignored = sorted(t for t in tables if t not in include)
    if ignored:
        notes.append(f"Tables not in DIABETES_INCLUDE_TABLES were not windowed: {', '.join(ignored)}.")
    settings = config.current_values(["DIABETES_INDEX_HOURS", "DIABETES_LOOKBACK_HOURS", "WINDOW_END_INCLUSIVE",
                                      "DIABETES_ALLOW_NEGATIVE_TIMES", "DIABETES_LAB_LAG_HOURS",
                                      "DIABETES_LAGGED_TABLES", "DIABETES_TIME_COLUMNS", "DIABETES_INCLUDE_TABLES"])
    return Windowed("diabetes", points, out, report, settings, time_columns, lags, notes)


@so.safe_errors("build diabetes points")
def diabetes_points(encounters, index_hours=None):
    """One prediction point per encounter and index hour, as a DataFrame.

    index_hours: one number or a list, in hours since GIM admission. It defaults to
    DIABETES_INDEX_HOURS. Points are ordered by encounter, then by index hour.
    """
    hours = config.require("DIABETES_INDEX_HOURS") if index_hours is None else index_hours
    hours = [float(h) for h in (hours if isinstance(hours, (list, tuple)) else [hours])]
    if not hours or not all(np.isfinite(hours)):
        raise WindowError("Index hours must be one or more finite numbers.")
    if len(set(hours)) != len(hours):
        raise WindowError("Index hours repeat, which would give an encounter the same point twice.")
    enc_col = config.require("DIABETES_ENCOUNTER_COLUMN")
    group_col = config.require("DIABETES_GROUP_COLUMN")
    _check_columns(encounters, "encounters", [_PART, enc_col, group_col])
    k, n = len(hours), len(encounters)
    points = pd.DataFrame({
        _PART: np.repeat(encounters[_PART].to_numpy(dtype=object), k),
        enc_col: np.repeat(encounters[enc_col].to_numpy(dtype=object), k),
        group_col: np.repeat(encounters[group_col].to_numpy(dtype=object), k),
        POINT_COLUMN: np.tile(np.arange(k, dtype=np.int64), n),
        INDEX_HOURS: np.tile(np.asarray(hours, dtype=float), n),
        ENCOUNTER_ROW: np.repeat(np.arange(n, dtype=np.int64), k),
    })
    return points


# ---- the edge rule --------------------------------------------------------------------

def before_start(offset_hours, start_hours):
    """True where an offset in hours falls before a window's start. The start itself is inside.

    An offset within EDGE_HOURS of the start counts as on it. A missing offset gives False.
    leakage_checks.check_outside_window() and explore's window status use this rule too.
    """
    return np.asarray(offset_hours, dtype=float) < np.asarray(start_hours, dtype=float) - EDGE_HOURS


def after_end(offset_hours, end_hours, end_inclusive):
    """True where an offset in hours falls after a window's end, or on it when the end is excluded.

    An offset within EDGE_HOURS of the end counts as on it. A missing offset gives False.
    """
    offset, end = np.asarray(offset_hours, dtype=float), np.asarray(end_hours, dtype=float)
    return offset > end + EDGE_HOURS if end_inclusive else offset >= end - EDGE_HOURS


# ---- parsing --------------------------------------------------------------------------

@so.safe_errors("parse times")
def parse_times(values, time_format=None):
    """Parse time text as UTC with one explicit format. Returns (times, counts).

    times: a Series of datetime64[ns, UTC], missing where the text is missing or won't
    parse. time_format defaults to HEART_TIMESTAMP_FORMAT, and nothing is guessed from the
    first value. Times with a zone (Z or an offset) are converted to UTC. Times without
    one are read as UTC. The two kinds are parsed separately, because pandas 2.2 reads a
    time without a zone in the offset of an earlier time in the same call.
    counts: parsed_with_zone, parsed_without_zone, missing (empty cells too), unparseable.
    """
    fmt = config.require("HEART_TIMESTAMP_FORMAT") if time_format is None else time_format
    raw = values if isinstance(values, pd.Series) else pd.Series(values)
    missing = (raw.isna() | _blank(raw)).to_numpy()
    if raw.dtype == object or pd.api.types.is_string_dtype(raw.dtype):
        zoned = ~missing & raw.astype(str).str.contains(_ZONE_SUFFIX, regex=True).to_numpy(dtype=bool)
    else:
        zoned = np.zeros(len(raw), dtype=bool)
    out = np.full(len(raw), np.datetime64("NaT"), dtype="datetime64[ns]")
    for group in (zoned, ~zoned & ~missing):
        if group.any():
            out[group] = _utc_ns(pd.to_datetime(raw[group], format=fmt, utc=True, errors="coerce"))
    ok = ~np.isnat(out)
    parsed = pd.Series(out, index=raw.index).dt.tz_localize("UTC")
    counts = {"parsed_with_zone": int((ok & zoned).sum()), "parsed_without_zone": int((ok & ~zoned).sum()),
              "missing": int(missing.sum()), "unparseable": int((~ok & ~missing).sum())}
    return parsed, counts


@so.safe_errors("read time numbers")
def numeric_times(values):
    """Read times as numbers of hours. Returns (a float array, counts like parse_times())."""
    raw = values if isinstance(values, pd.Series) else pd.Series(values)
    missing = (raw.isna() | _blank(raw)).to_numpy()
    numbers = pd.to_numeric(raw, errors="coerce").to_numpy(dtype=float, na_value=np.nan)
    good = np.isfinite(numbers)
    hours = np.where(good, numbers, np.nan)   # a new array: pandas 3 hands out read-only ones
    return hours, {"parsed": int(good.sum()), "missing": int(missing.sum()),
                   "unparseable": int((~good & ~missing).sum())}


# ---- checks and reports -------------------------------------------------------------

@so.safe_errors("recheck windows")
def rows_outside_window(windowed):
    """Recheck every kept timed row against its point's window. Returns {table: rows outside}.

    It should give 0 for every table that window_tables() returned. Rows with no usable
    time count as outside.
    """
    inclusive = windowed.settings.get("WINDOW_END_INCLUSIVE")
    allow_negative = windowed.settings.get("DIABETES_ALLOW_NEGATIVE_TIMES")
    start_all = windowed.points[WINDOW_START].to_numpy(dtype=float)
    end_all = windowed.points[WINDOW_END].to_numpy(dtype=float)
    out = {}
    for table, frame in windowed.tables.items():
        if HOURS_FROM_INDEX not in frame.columns:
            continue
        rows = frame[POINT_ROW].to_numpy(dtype=np.int64)
        h = frame[HOURS_FROM_INDEX].to_numpy(dtype=float)
        late = after_end(h + windowed.lags.get(table, 0.0), end_all[rows], inclusive)
        bad = ~np.isfinite(h) | before_start(h, start_all[rows]) | late
        if windowed.track == "diabetes" and allow_negative is False:
            bad |= before_start(numeric_times(frame[windowed.time_columns[table]])[0], 0.0)
        out[table] = int(bad.sum())
    return out


@so.safe_errors("collect window sources")
def window_sources(windowed):
    """{table: (event times, index times)} for every kept timed row, for check_outside_window().

    leakage_checks.check_outside_window() takes these pairs and places each row in the
    window by its own rules, so it checks this module's filter from the raw times.
    Heart: each row's time comes from the column that placed it (time_source for labs,
    which follows MISSING_RESULT_TIME_RULE), parsed with the HEART_TIMESTAMP_FORMAT the
    window used, against its point's presentation_time. Diabetes: hours since admission,
    against its point's index_hours. Untimed tables have no times, so they're left out.
    """
    out = {}
    for table, frame in windowed.tables.items():
        if HOURS_FROM_INDEX not in frame.columns:
            continue
        rows = frame[POINT_ROW].to_numpy(dtype=np.int64)
        if windowed.track == "heart":
            if TIME_SOURCE in frame.columns:
                source = frame[TIME_SOURCE].to_numpy(dtype=object)
                text = np.full(len(frame), np.nan, dtype=object)
                for column in pd.unique(source):
                    picked = source == column
                    text[picked] = frame[column].to_numpy(dtype=object)[picked]
            else:
                text = frame[windowed.time_columns[table]].to_numpy(dtype=object)
            event = parse_times(pd.Series(text), windowed.settings.get("HEART_TIMESTAMP_FORMAT"))[0]
            index = windowed.points[INDEX_TIME].iloc[rows].reset_index(drop=True)
        else:
            event = pd.Series(numeric_times(frame[windowed.time_columns[table]].reset_index(drop=True))[0])
            index = pd.Series(windowed.points[INDEX_HOURS].to_numpy(dtype=float)[rows])
        out[table] = (event, index)
    return out


@so.safe_errors("build the window report")
def report_tables(windowed, min_cell=None):
    """The window report as tables marked aggregate, with small counts suppressed.

    Returns a dict of DataFrames: "points", "parse", "windows", and for heart labs
    "lab_times". In "windows", rows counts rows for heart, and pairs of a row and a
    point for diabetes timed tables (a row with no encounter counts once).
    """
    k = _min_cell(min_cell)
    report = windowed.report
    out = {"points": _suppressed_row_table([("all points", report["points"])], "group", k)}
    parse = [(f"{table}.{column}", counts) for (table, column), counts in report["parse"].items()]
    out["parse"] = _suppressed_row_table(parse, "time column", k)
    out["windows"] = _suppressed_row_table(list(report["windows"].items()), "table", k, order=WINDOW_PARTS)
    if "lab_times" in report:
        parts = report["lab_times"]
        table = _suppressed_row_table([("labs", parts)], "table", k, order=LAB_TIME_PARTS)
        a, b = table.loc[0, "inside_by_result_only"], table.loc[0, "inside_by_collection_only"]
        visible = so.SUPPRESSED not in (a, b)
        table["changed_by_lab_time_column"] = [int(a) + int(b) if visible else so.SUPPRESSED]
        out["lab_times"] = so.mark_aggregate(table)
    return out


def print_report(windowed, min_cell=None):
    """Print the window report: suppressed counts, then any notes.

    Each table is suppressed on its own. The labs row of "Rows inside and outside the
    windows" and "Lab rows by time column" split the same lab rows, as explore's Q08 and
    Q09 do. So subtracting one from another can show a count that one of them hides.
    Whether HDN's small-count rule covers tables read together is Q33 (pending organizers).
    """
    titles = {"points": "Prediction points", "parse": "Time parsing (rows)",
              "windows": "Rows inside and outside the windows",
              "lab_times": "Lab rows by time column (LAB_TIME_COLUMN), before the missing-result rule"}
    for name, table in report_tables(windowed, min_cell).items():
        so.print_table(table, title=titles.get(name, name))
        print()
    for note in windowed.notes:
        print("Note:", note)


def require_all(requests, extra_missing=()):
    """Read several settings at once. Raise one MissingSettingError naming every empty one.

    requests: (name, key) pairs, key None for a whole setting. Returns a dict keyed by
    name, or by (name, key) for a dict entry. extra_missing: more lines to add to the
    error, such as settings kept outside config.py. config.py could offer this helper.
    """
    values, lines = {}, list(extra_missing)
    for name, key in requests:
        try:
            values[name if key is None else (name, key)] = config.require(name, key)
        except config.MissingSettingError:
            meta, value = config.info(name), config.get(name)
            if key is not None:
                where = f"{name}[{key!r}]"
            elif isinstance(value, dict) and any(v is None for v in value.values()):
                where = f"{name} entries {', '.join(repr(k) for k, v in value.items() if v is None)}"
            else:
                where = name
            lines.append(f"  {where} ({meta.status}): {meta.reason}")
    if lines:
        noun = "setting this step needs has" if len(lines) == 1 else "settings this step needs have"
        raise config.MissingSettingError(
            f"{len(lines)} {noun} no value yet:\n" + "\n".join(lines)
            + "\nSet them with config.configure(NAME=value) once they're known. "
              "config.list_open_settings() lists every empty setting.")
    return values


def count_text(count):
    """A count for a message: the number, or "fewer than MIN_CELL" when it's small.

    While MIN_CELL has no value, any count above 0 shows as "some".
    """
    count = int(count)
    k = config.get("MIN_CELL")
    k = k if isinstance(k, int) and not isinstance(k, bool) and k >= 1 else None
    if count == 0 or (k is not None and count >= k):
        return str(count)
    return f"fewer than {k}" if k is not None else "some"


# ---- heart helpers --------------------------------------------------------------------

def _lab_times(labs, time_format, lab_column, rule, report):
    """Each lab row's time under LAB_TIME_COLUMN and the missing-result rule.

    Returns (times, source, dropped, parsed). source names the column that placed each
    row. dropped marks rows the "drop" rule removes. parsed holds each time column found.
    """
    need = [lab_column]
    if lab_column == "result_available_time" and rule == "collection_time":
        need.append("collection_time")
    _check_columns(labs, "labs", need)
    parsed = {}
    for column in ("result_available_time", "collection_time"):
        if column in labs.columns:
            parsed[column], report["parse"][("labs", column)] = parse_times(labs[column], time_format)
    n = len(labs)
    if lab_column == "collection_time":
        return parsed[lab_column], np.full(n, lab_column, dtype=object), np.zeros(n, dtype=bool), parsed
    result = parsed["result_available_time"]
    unusable = result.isna().to_numpy()
    if rule == "drop":
        return result, np.full(n, "result_available_time", dtype=object), unusable, parsed
    times = result.where(~unusable, parsed["collection_time"])
    source = np.where(unusable, "collection_time", "result_available_time").astype(object)
    return times, source, np.zeros(n, dtype=bool), parsed


def _window_heart_rows(frame, codes, index_ns, times, dropped, edges):
    """Keep rows inside their encounter's window. Returns (kept rows, counts, kept positions)."""
    lookback, window_hours, inclusive = edges
    has_enc = codes >= 0
    row_index = _row_index(codes, index_ns)
    has_index = has_enc & ~np.isnat(row_index)
    t = _utc_ns(times)
    dropped = dropped & has_index
    usable = has_index & ~np.isnat(t) & ~dropped
    delta = t - row_index
    inside, before, after = _heart_split(delta, usable, lookback, window_hours, inclusive)
    rows = np.flatnonzero(inside)
    kept = frame.iloc[rows].reset_index(drop=True)
    kept[POINT_COLUMN] = 0
    kept[POINT_ROW] = codes[rows]
    kept[HOURS_FROM_INDEX] = delta[rows] / _HOUR
    parts = {"inside": int(inside.sum()), "before_start": int(before.sum()), "after_end": int(after.sum()),
             "no_usable_time": int((has_index & ~dropped & np.isnat(t)).sum()),
             "dropped_no_result_time": int(dropped.sum()),
             "no_index": int((has_enc & np.isnat(row_index)).sum()), "no_encounter": int((~has_enc).sum())}
    return kept, parts, rows


def _row_index(codes, index_ns):
    """Each row's index time, NaT when the row has no encounter or the encounter has no index time."""
    out = np.full(len(codes), np.datetime64("NaT"), dtype="datetime64[ns]")
    has_enc = codes >= 0
    out[has_enc] = index_ns[codes[has_enc]]
    return out


def _heart_split(delta, usable, lookback, window_hours, inclusive):
    """Usable rows inside the window, before its start, and after its end, by the shared edge rule."""
    hours = delta / _HOUR   # the same hours as HOURS_FROM_INDEX. NaT gives NaN.
    before = usable & before_start(hours, -lookback)
    after = usable & after_end(hours, window_hours, inclusive)
    return usable & ~before & ~after, before, after


def _lab_time_choice(parsed, codes, index_ns, edges):
    """How many lab rows each LAB_TIME_COLUMN choice puts inside the window, before any rule."""
    lookback, window_hours, inclusive = edges
    row_index = _row_index(codes, index_ns)
    has_index = ~np.isnat(row_index)
    by = {}
    for column in ("result_available_time", "collection_time"):
        t = _utc_ns(parsed[column])
        ok = has_index & ~np.isnat(t)
        by[column] = (ok, _heart_split(t - row_index, ok, lookback, window_hours, inclusive)[0])
    (r_ok, r_in), (c_ok, c_in) = by["result_available_time"], by["collection_time"]
    both = r_ok & c_ok
    masks = {"inside_by_both": both & r_in & c_in, "inside_by_result_only": both & r_in & ~c_in,
             "inside_by_collection_only": both & ~r_in & c_in, "outside_by_both": both & ~r_in & ~c_in,
             "no_result_time_collection_inside": ~r_ok & c_in,
             "no_result_time_collection_outside": ~r_ok & c_ok & ~c_in,
             "no_collection_time": has_index & ~c_ok}
    return {name: int(mask.sum()) for name, mask in masks.items()}


# ---- diabetes helpers -----------------------------------------------------------------

def _check_points(points, encounters, keys, enc_col, group_col):
    if not isinstance(points, pd.DataFrame):
        raise WindowError("points must be a DataFrame.")
    _check_columns(points, "points", [_PART, enc_col, POINT_COLUMN, INDEX_HOURS])
    _check_ids(points, "points", enc_col)
    _check_unique(points, "points", [_PART, enc_col, POINT_COLUMN])
    hours = pd.to_numeric(points[INDEX_HOURS], errors="coerce").to_numpy(dtype=float, na_value=np.nan)
    bad = int((~np.isfinite(hours)).sum())
    if bad:
        raise WindowError(f"{count_text(bad)} points have no finite index_hours.")
    point_ids = pd.to_numeric(points[POINT_COLUMN], errors="coerce").to_numpy(dtype=float, na_value=np.nan)
    if not np.all(np.isfinite(point_ids) & (point_ids == np.round(point_ids))):
        raise WindowError("The point column must hold whole numbers.")
    codes = keys.codes(points)
    orphans = int((codes < 0).sum())
    if orphans:
        raise WindowError(f"{count_text(orphans)} points match no encounter in the same partition.")
    out = points[[_PART, enc_col, POINT_COLUMN]].reset_index(drop=True)
    out[POINT_COLUMN] = point_ids.astype(np.int64)
    out[group_col] = encounters[group_col].to_numpy(dtype=object)[codes]
    out[INDEX_HOURS] = hours
    out[ENCOUNTER_ROW] = codes
    return out[[_PART, enc_col, group_col, POINT_COLUMN, INDEX_HOURS, ENCOUNTER_ROW]]


def _window_diabetes_rows(frame, codes, points, hours, lookback, lag, inclusive, allow_negative, n_enc):
    """Pair each row with each point of its encounter, and keep the pairs inside the window."""
    has_enc = codes >= 0
    enc_of_point = points[ENCOUNTER_ROW].to_numpy(dtype=np.int64)
    point_ids = points[POINT_COLUMN].to_numpy(dtype=np.int64)
    index_all = points[INDEX_HOURS].to_numpy(dtype=float)
    has_point = np.zeros(max(n_enc, 1), dtype=bool)
    has_point[enc_of_point] = True
    safe_codes = np.where(has_enc, codes, 0)
    paired_any = has_enc & has_point[safe_codes]
    parts = dict.fromkeys(("inside", "before_start", "after_end", "not_yet_known", "negative_time",
                           "no_usable_time"), 0)
    parts["no_point"] = int((has_enc & ~paired_any).sum())
    parts["no_encounter"] = int((~has_enc).sum())
    pieces = []
    for p in np.unique(point_ids):
        point_of_enc = np.full(max(n_enc, 1), -1, dtype=np.int64)
        selected = np.flatnonzero(point_ids == p)
        point_of_enc[enc_of_point[selected]] = selected
        row_point = np.where(paired_any, point_of_enc[safe_codes], -1)
        paired = row_point >= 0
        index_h = np.where(paired, index_all[np.maximum(row_point, 0)], np.nan)
        h = hours - index_h
        usable = paired & np.isfinite(h)
        past_index = usable & after_end(h, 0.0, inclusive)
        not_yet = usable & ~past_index & after_end(h + lag, 0.0, inclusive)
        before = usable & ~past_index & ~not_yet & before_start(h, -lookback)
        negative = usable & ~past_index & ~not_yet & ~before & (not allow_negative) & before_start(hours, 0.0)
        inside = usable & ~past_index & ~not_yet & ~before & ~negative
        for name, mask in (("inside", inside), ("before_start", before), ("after_end", past_index),
                           ("not_yet_known", not_yet), ("negative_time", negative),
                           ("no_usable_time", paired & ~np.isfinite(h))):
            parts[name] += int(mask.sum())
        rows = np.flatnonzero(inside)
        if rows.size:
            piece = frame.iloc[rows].reset_index(drop=True)
            piece[POINT_COLUMN] = int(p)
            piece[POINT_ROW] = row_point[rows]
            piece[HOURS_FROM_INDEX] = h[rows]
            pieces.append(piece)
    if pieces:
        kept = pd.concat(pieces, ignore_index=True) if len(pieces) > 1 else pieces[0]
    else:
        kept = frame.iloc[0:0].reset_index(drop=True)
        kept[POINT_COLUMN] = np.zeros(0, dtype=np.int64)
        kept[POINT_ROW] = np.zeros(0, dtype=np.int64)
        kept[HOURS_FROM_INDEX] = np.zeros(0, dtype=float)
    return kept, parts


# ---- shared helpers -------------------------------------------------------------------

class KeyIndex:
    """Maps (partition, encounter) pairs to the rows of a table that holds each pair once.

    Rows join only within their own partition, so the same encounter number in two
    partitions stays two encounters. Raises WindowError when the table has a missing ID,
    a partition outside config.PARTITIONS, or a repeated pair.
    """

    def __init__(self, frame, enc_col, table="table"):
        _check_columns(frame, table, [_PART, enc_col])
        _check_ids(frame, table, enc_col)
        missing = int(frame[enc_col].isna().sum())
        if missing:
            raise WindowError(f"{count_text(missing)} {table} rows have no {enc_col}.")
        self.enc_col = enc_col
        self.parts = pd.Index(config.PARTITIONS)
        part_codes = self.parts.get_indexer(frame[_PART])
        outside = int((part_codes < 0).sum())
        if outside:
            raise WindowError(f"{count_text(outside)} {table} rows have a {_PART} value outside "
                              f"config.PARTITIONS ({', '.join(config.PARTITIONS)}).")
        _check_unique(frame, table, [_PART, enc_col])
        self.encs = pd.Index(pd.unique(frame[enc_col].to_numpy(dtype=object)))
        enc_codes = self.encs.get_indexer(frame[enc_col])
        self.lookup = np.full(len(self.parts) * max(len(self.encs), 1), -1, dtype=np.int64)
        self.lookup[part_codes * len(self.encs) + enc_codes] = np.arange(len(frame), dtype=np.int64)

    def codes(self, frame):
        """The row of each frame row's encounter, or -1 when there's none."""
        part_codes = self.parts.get_indexer(frame[_PART])
        enc_codes = self.encs.get_indexer(frame[self.enc_col])
        ok = (part_codes >= 0) & (enc_codes >= 0)
        out = np.full(len(frame), -1, dtype=np.int64)
        out[ok] = self.lookup[part_codes[ok] * len(self.encs) + enc_codes[ok]]
        return out


def _encounters(tables, enc_col, extra_columns):
    """The encounters table, checked, and a KeyIndex over its rows."""
    if "encounters" not in tables:
        raise WindowError("The encounters table is needed, since it defines the prediction points.")
    encounters = tables["encounters"].reset_index(drop=True)
    _check_columns(encounters, "encounters", [_PART, enc_col] + list(extra_columns))
    return encounters, KeyIndex(encounters, enc_col, "encounters")


def _pass_through(frame, table, keys, report, enc_col):
    codes = keys.codes(frame)
    rows = np.flatnonzero(codes >= 0)
    kept = frame.iloc[rows].reset_index(drop=True)
    kept[ENCOUNTER_ROW] = codes[rows]
    report["windows"][table] = {"kept": int(rows.size), "no_encounter": int(len(frame) - rows.size)}
    return kept


def _note_repeats(kept, table, notes, key, enc_col):
    """Note when a table keyed on the encounter alone keeps several rows for one point."""
    if key is None or tuple(key) != (enc_col,) or not len(kept):
        return
    repeats = int((np.bincount(kept[POINT_ROW].to_numpy(dtype=np.int64)) > 1).sum())
    if repeats:
        notes.append(f"{table}: {count_text(repeats)} points keep more than one row inside the window, "
                     f"though its key is {enc_col}. Each one is kept.")


def _check_table_dict(tables):
    if not isinstance(tables, dict) or not all(isinstance(f, pd.DataFrame) for f in tables.values()):
        raise WindowError("tables must be a dict of table name to DataFrame.")


def _maybe_included(name):
    switches = config.get(name) or {}
    return {table for table, value in switches.items() if value is not False}


def _check_included_tables_exist(tables, include, name):
    absent = [t for t, on in include.items() if on and t not in tables]
    if absent:
        raise WindowError(f"{name} includes {', '.join(absent)}, but no such table was given.")


def _check_columns(frame, table, columns):
    missing = [c for c in columns if c not in frame.columns]
    if missing:
        hint = f" Add {_PART} to each table when loading it." if _PART in missing else ""
        raise WindowError(f"{table} has no column {', '.join(missing)}.{hint}")


def _check_ids(frame, table, column):
    kind = infer_dtype(frame[column], skipna=True)
    if kind not in ("string", "empty"):
        raise WindowError(f"{column} in {table} isn't text. Read IDs as text, for example with "
                          "config.read_csv_options(), so leading zeros survive and joins match.")


def _check_unique(frame, table, columns):
    repeats = int(frame.duplicated(columns).sum())
    if repeats:
        raise WindowError(f"{table} has {count_text(repeats)} rows that repeat a key of {', '.join(columns)}. "
                          "Each key should appear once (pending HDN check).")


def _blank(series):
    if series.dtype == object or pd.api.types.is_string_dtype(series.dtype):
        return series.notna() & series.astype(str).str.strip().eq("")
    return pd.Series(False, index=series.index)


def _utc_ns(times):
    series = times if isinstance(times, pd.Series) else pd.Series(times)
    if getattr(series.dt, "tz", None) is not None:
        series = series.dt.tz_convert(None)
    return series.to_numpy(dtype="datetime64[ns]")


def _min_cell(min_cell):
    k = config.require("MIN_CELL") if min_cell is None else min_cell
    if not (isinstance(k, int) and not isinstance(k, bool) and k >= 1):
        raise so.OutputRuleError("min_cell must be a whole number of at least 1.")
    return k


def _suppressed_row_table(items, label, k, order=None):
    """One row per (name, parts) item. Each row's parts are suppressed together, as parts of one total."""
    names = []
    for _, parts in items:
        names.extend(p for p in parts if p not in names)
    if order is not None:
        names = [p for p in order if p in names] + [p for p in names if p not in order]
    records = []
    for name, parts in items:
        shown = so.safe_counts(parts, min_cell=k)
        total = int(sum(parts.values()))
        record = {label: name, "total": total if (total == 0 or total >= k) else so.SUPPRESSED}
        record.update({p: shown.get(p, "") for p in names})
        records.append(record)
    return so.mark_aggregate(pd.DataFrame(records, columns=[label, "total"] + names))
