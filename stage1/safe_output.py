"""Safe output: suppressed counts, quantile summaries, safe errors, and guarded writes.

Status: prep code written before kickoff, as inspiration. It isn't a design decision,
and nothing here is chosen for the team. It gives Stage 1 code one route for showing or
saving anything, so nothing shown, or saved in OUTPUT_DIR, describes a person or a very
small group. Row-level files, such as test predictions, go through write_row_level() to
ROW_LEVEL_DIR instead, which stays in HDN.
Tested: on fake data only, in a laptop copy of HDN's package versions (Python 3.10.17,
numpy 1.25.2, pandas 2.2.0, scikit-learn 1.4.0, scipy 1.11.4, statsmodels 0.14.1).

Assumptions, unchecked until confirmed after kickoff:
  * A group with fewer than MIN_CELL rows is a very small group. So is a group with fewer
    than MIN_CELL events or non-events, zero included, since then nearly everyone in it
    shares an outcome (pending organizers).
  * Other zero counts, such as "no missing values", may be shown (pending organizers).
  * Suppression protects one table at a time. Two tables over the same rows with
    different groupings can still be subtracted from each other (pending organizers).
  * A quantile describes a group, not a person, when at least MIN_CELL values lie on each
    side of it (pending organizers).
  * Plots may not leave HDN, so this module makes tables only (pending organizers).
  * Notebook errors are shown through IPython, so install_notebook_guard() can replace
    their text (pending HDN check).

Open choices (settings with no default, in config.py):
  * MIN_CELL: the smallest count any output may show (pending organizers)

Functions:
    count_table(data, by, event=None)         group sizes, events, and non-events, suppressed
    suppress_table(table, label_columns)      the same rules for a table already aggregated
    suppress_rows(n, events=None)             which rows of a count table to hide
    safe_counts({"inside": a, "outside": b})  named parts of one total, suppressed together
    quantile_summary(values)                  n, missing, p5, p50, p95 (never min or max)
    quantile_table(data, value, by=None)      the same, per group
    column_overview(data)                     column names, dtypes, and missing counts
    print_table(table)                        prints only tables made here
    with safe_errors("step", columns=...):    errors show their type and column names only
    install_notebook_guard()                  the same for every notebook cell, and raw
                                              DataFrames left as a cell's result show only
                                              their shape
    write_output("name.txt", text)            writes text inside OUTPUT_DIR only
    write_row_level("name.csv", text)         writes row-level text inside ROW_LEVEL_DIR,
                                              which stays in HDN, apart from OUTPUT_DIR

Suppression rules. A row is hidden when its count, or its event or non-event count, is
below MIN_CELL. Its label is hidden too, since a category name can point to a tiny group.
Complementary suppression then hides more rows, smallest first, until the hidden rows
together hold at least MIN_CELL in every count. Subtracting the visible rows from a total
then reveals only that merged group, which passes the same rule. It's shown as one row,
"N groups suppressed".

Never pass a raw table to print() or display(). Notebooks echo the last expression in a
cell, so end cells with print_table(...) or a plain message. The notebook guard covers
only errors a cell raises, and raw DataFrames and Series that a cell echoes or passes to
display(), alone or inside a list, dict, or tuple. Everything else shows as usual. That
includes print(df), an Index such as df.index, numpy and pandas arrays, and values taken
out of a table, such as a list, set, dict, tuple, or single value. It also includes text
built from values, such as an f-string or the output of to_string() or to_csv(). So do
df.style and other HTML objects, and the text of warnings, logging, and
traceback.print_exc(). Keep IPython's %xmode at its default, since Verbose mode prints
local variables, which can hold data.
"""
from __future__ import annotations

import contextlib
import html
import os
import re
import sys
import sysconfig
import traceback

import numpy as np
import pandas as pd

from stage1 import config

SUPPRESSED = "suppressed"
MISSING_LABEL = "(missing)"
DEFAULT_QUANTILES = (0.05, 0.5, 0.95)
_AGGREGATE_ATTR = "stage1_aggregate"
_EVENT = "__stage1_event__"
_RESERVED = ("n", "events", "non_events", "event_rate", "rows", "n_missing")
_MAX_NAMES = 20


class SafeError(config.Stage1Error, RuntimeError):
    """An error whose message names only its type, place, step, and column names."""


class OutputRuleError(config.Stage1Error, ValueError):
    """An output was refused because it could show identifiers, text, or values."""


# ---- suppression ----------------------------------------------------------------------

def suppress_rows(n, events=None, min_cell=None):
    """Return a boolean array, True for each row of a count table to hide.

    n:      each row's count. Rows are groups that partition one total.
    events: each row's event count, if the table splits an outcome. Non-events are n - events.
    """
    k = _min_cell(min_cell)
    n = _count_array(n, "n")
    if events is None:
        cells = (n,)
        hide = (n > 0) & (n < k)
    else:
        ev = _count_array(events, "events")
        if ev.shape != n.shape:
            raise OutputRuleError("events and n must have the same length.")
        non = n - ev
        if (non < 0).any():
            raise OutputRuleError("An event count is larger than its group count.")
        cells = (n, ev, non)
        hide = (n > 0) & ((n < k) | (ev < k) | (non < k))
    hide = hide.copy()
    while hide.any() and not hide.all():
        if hide.sum() >= 2 and all(int(c[hide].sum()) >= k for c in cells):
            break
        visible = np.flatnonzero(~hide)
        positive = visible[n[visible] > 0]
        pool = positive if positive.size else visible
        hide[pool[np.argmin(n[pool])]] = True
    return hide


def suppress_table(table, label_columns, n="n", events=None, min_cell=None, total=False):
    """Apply the suppression rules to a table with one row per group.

    Visible rows keep every column. Hidden rows merge into one "N groups suppressed" row,
    whose counts show only when they pass the rules and whose other columns are hidden.
    With total=True, a last row holds the totals, under the same rules. With events, a
    non_events column is added after it.
    """
    k = _min_cell(min_cell)
    labels = [label_columns] if isinstance(label_columns, str) else list(label_columns)
    _require_columns(table, labels + [n] + ([events] if events is not None else []))
    hide = suppress_rows(table[n].to_numpy(), None if events is None else table[events].to_numpy(), k)
    columns = list(table.columns)
    if events is not None and "non_events" not in columns:
        columns.insert(columns.index(events) + 1, "non_events")
    records = []
    for record, hidden in zip(table.to_dict("records"), hide):
        if hidden:
            continue
        record[n] = int(record[n])
        if events is not None:
            record[events] = int(record[events])
            record["non_events"] = record[n] - record[events]
        records.append(record)
    hidden_count = int(hide.sum())
    if hidden_count:
        merged = {c: SUPPRESSED for c in columns}
        noun = "group" if hidden_count == 1 else "groups"
        merged.update(_label_cells(labels, f"{hidden_count} {noun} suppressed"))
        merged.update(_count_cells(table, hide, n, events, k))
        records.append(merged)
    if total:
        row = {c: "" for c in columns}
        row.update(_label_cells(labels, "Total"))
        row.update(_count_cells(table, np.ones(len(table), dtype=bool), n, events, k))
        records.append(row)
    return mark_aggregate(pd.DataFrame(records, columns=columns))


def count_table(data, by, event=None, min_cell=None, total=True):
    """Count rows per group, and events and non-events if event names a 0/1 column.

    Missing group values become their own group, "(missing)". Grouping by an identifier or
    free-text column is refused, since the group labels would print them.
    """
    k = _min_cell(min_cell)
    by = [by] if isinstance(by, str) else list(by)
    if not by:
        raise OutputRuleError("count_table needs at least one column to group by.")
    _require_columns(data, by + ([event] if event is not None else []))
    _refuse_never_print(by, "group by")
    clash = [c for c in by if c in _RESERVED]
    if clash:
        raise OutputRuleError(f"Rename {', '.join(clash)} before grouping, since the output uses that name.")
    work = data[by].copy()
    work[_EVENT] = _binary(data[event], event) if event is not None else 0
    grouped = work.groupby(by, dropna=False, sort=False, observed=True)
    if event is None:
        table = grouped.size().rename("n").reset_index()
    else:
        table = grouped.agg(n=(_EVENT, "size"), events=(_EVENT, "sum")).reset_index()
    table = _readable_labels(table, by)
    out = suppress_table(table, by, n="n", events="events" if event is not None else None,
                         min_cell=k, total=total)
    if event is not None:
        out["event_rate"] = [_rate(e, m) for e, m in zip(out["events"], out["n"])]
    return mark_aggregate(out)


def safe_counts(counts, min_cell=None):
    """Suppress named counts that split one total, such as rows before, inside, and after a window.

    Pass every part of the total together, so complementary suppression covers them all.
    Returns a dict with each count, or SUPPRESSED.
    """
    names = list(counts)
    values = [counts[name] for name in names]
    hide = suppress_rows(values, None, min_cell)
    return {name: (SUPPRESSED if hidden else int(value)) for name, value, hidden in zip(names, values, hide)}


# ---- quantiles ------------------------------------------------------------------------

def quantile_summary(values, min_cell=None, quantiles=DEFAULT_QUANTILES, name="values"):
    """n, n_missing, and quantiles (p5, p50, p95 by default) of one numeric column.

    Minimum and maximum are never reported. A quantile shows only when at least MIN_CELL
    values lie on each side of it, so p5 and p95 need about 20 x MIN_CELL values. n and
    n_missing show together, only when each is 0 or at least MIN_CELL. NaN and infinite
    values count as missing.
    """
    k = _min_cell(min_cell)
    qs = _check_quantiles(quantiles)
    arr = _numeric(values, name)
    finite = np.isfinite(arr)
    n, n_missing = int(finite.sum()), int(arr.size - finite.sum())
    shown = _zero_or_at_least(n, k) and _zero_or_at_least(n_missing, k)
    out = {"n": n if shown else SUPPRESSED, "n_missing": n_missing if shown else SUPPRESSED}
    out.update(_quantile_cells(arr[finite], qs, k))
    return out


def quantile_table(data, value, by=None, min_cell=None, quantiles=DEFAULT_QUANTILES):
    """quantile_summary() per group, with groups under MIN_CELL rows merged and hidden."""
    k = _min_cell(min_cell)
    qs = _check_quantiles(quantiles)
    by = [] if by is None else ([by] if isinstance(by, str) else list(by))
    _require_columns(data, [value] + by)
    _refuse_never_print([value] + by, "summarize")
    arr = _numeric(data[value], value)
    if by:
        positions = data.groupby(by, dropna=False, sort=False, observed=True).indices
        groups = [(key if isinstance(key, tuple) else (key,), pos) for key, pos in positions.items()]
        labels = list(by)
    else:
        groups = [(("all rows",), np.arange(len(data)))]
        labels = ["group"]
    names = [_quantile_name(q) for q in qs]
    columns = labels + ["rows", "n", "n_missing"] + names
    sizes = [len(pos) for _, pos in groups]
    hide = suppress_rows(sizes, None, k)
    records = []
    for (key, pos), hidden in zip(groups, hide):
        if hidden:
            continue
        record = dict(zip(labels, (_label(v) for v in key)))
        record["rows"] = len(pos)
        record.update(quantile_summary(arr[pos], k, qs))
        records.append(record)
    records.sort(key=lambda r: tuple(_sort_key(r[c]) for c in labels))
    hidden_count = int(hide.sum())
    if hidden_count:
        merged = {c: SUPPRESSED for c in columns}
        noun = "group" if hidden_count == 1 else "groups"
        merged.update(_label_cells(labels, f"{hidden_count} {noun} suppressed"))
        rows = int(np.asarray(sizes)[hide].sum())
        merged["rows"] = rows if _zero_or_at_least(rows, k) else SUPPRESSED
        records.append(merged)
    return mark_aggregate(pd.DataFrame(records, columns=columns))


def column_overview(data, min_cell=None):
    """One row per column: name, dtype, and present and missing counts (suppressed in pairs)."""
    k = _min_cell(min_cell)
    total = len(data)
    rows = []
    for position in range(data.shape[1]):
        series = data.iloc[:, position]
        missing = int(series.isna().sum())
        present = total - missing
        shown = _zero_or_at_least(present, k) and _zero_or_at_least(missing, k)
        pct = (round(100.0 * missing / total, 1) if total else "") if shown else SUPPRESSED
        rows.append({"column": str(data.columns[position]), "dtype": str(series.dtype),
                     "present": present if shown else SUPPRESSED,
                     "missing": missing if shown else SUPPRESSED, "pct_missing": pct})
    return mark_aggregate(pd.DataFrame(rows, columns=["column", "dtype", "present", "missing", "pct_missing"]))


# ---- printing -------------------------------------------------------------------------

def mark_aggregate(table):
    """Mark a table as aggregate by construction, so print_table() will print it."""
    table.attrs[_AGGREGATE_ATTR] = True
    return table


def is_aggregate(table):
    return isinstance(table, pd.DataFrame) and table.attrs.get(_AGGREGATE_ATTR) is True


def print_table(table, title=None):
    """Print a table made by this module. Anything else is refused, so raw rows can't slip out."""
    if not is_aggregate(table):
        raise OutputRuleError("print_table prints only tables made by safe_output, such as count_table. "
                              "Use mark_aggregate() on a table that is aggregate by construction.")
    if title:
        print(title)
    print(table.to_string(index=False) if len(table) else "(no rows)")


# ---- errors ---------------------------------------------------------------------------

class safe_errors(contextlib.ContextDecorator):
    """Turn any error into a SafeError that names only its type, place, step, and columns.

    Use it as "with safe_errors("build features", columns=frame.columns):" or as a
    decorator, @safe_errors("build features"). Stage1Error messages, which hold no data
    values, pass through unchanged. KeyboardInterrupt and SystemExit pass through too.
    """

    def __init__(self, step="", columns=()):
        self.step = str(step)
        self.columns = _column_names(columns)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc is None or not isinstance(exc, Exception) or isinstance(exc, config.Stage1Error):
            return False
        raise SafeError(safe_error_message(exc, step=self.step, columns=self.columns)) from None


def safe_error_message(exc, step="", columns=()):
    """A message for exc that holds no data values.

    It gives the error type, the innermost frame outside installed libraries, the step,
    the columns involved, and any known column names that appear in the error's text.
    The error's own text is never included.
    """
    names = _column_names(columns)
    where = _error_location(getattr(exc, "__traceback__", None))
    head = type(exc).__name__ + (f" during {step}" if step else "") + (f", at {where}" if where else "")
    parts = [head + "."]
    if names:
        parts.append(f"Columns involved: {_join_limited(names)}.")
    mentioned = _names_in_error(exc, names)
    if mentioned:
        parts.append(f"Column names in the error: {_join_limited(mentioned)}.")
    parts.append("The error's own text is hidden because it can hold data values. "
                 "To see it, rerun the step on fake data.")
    return " ".join(parts)


def install_notebook_guard(shell=None, hide_raw_tables=True):
    """Make notebook errors show only their type, place, and column names.

    With hide_raw_tables, a DataFrame or Series left as a cell's last expression, or
    passed to display(), shows only its shape, unless it came from this module. print()
    and other objects aren't covered (see the module docstring). Run it once in the first
    cell. Returns True when installed.
    Stage1Error messages show as they are. remove_notebook_guard() undoes it. The HDN
    mirror has no IPython, so this was tested with IPython 9.19.1 in the repo's app
    environment, through InteractiveShell.run_cell.
    """
    if shell is None:
        try:
            from IPython import get_ipython
        except ImportError:
            print("IPython isn't available here, so the notebook guard isn't installed.")
            return False
        shell = get_ipython()
        if shell is None:
            print("This isn't running inside IPython, so the notebook guard isn't installed.")
            return False
    shell.set_custom_exc((Exception,), _notebook_error_handler)
    if hide_raw_tables:
        formatters = shell.display_formatter.formatters
        for kind in (pd.DataFrame, pd.Series):
            formatters["text/plain"].for_type(kind, _plain_table_printer)
            formatters["text/html"].for_type(kind, _html_table_printer)
    return True


def remove_notebook_guard(shell=None):
    if shell is None:
        from IPython import get_ipython
        shell = get_ipython()
    if shell is None:
        return
    shell.set_custom_exc((), None)
    formatters = shell.display_formatter.formatters
    for kind in (pd.DataFrame, pd.Series):
        for mime in ("text/plain", "text/html"):
            formatters[mime].pop(kind, None)


def _table_notice(obj):
    shape = " x ".join(str(s) for s in getattr(obj, "shape", ()))
    return (f"A {type(obj).__name__} of shape {shape} isn't shown, since it can hold data. "
            "Use print_table() for aggregate tables.")


def _plain_table_printer(obj, p, cycle):
    p.text(obj.to_string(index=False) if is_aggregate(obj) else _table_notice(obj))


def _html_table_printer(obj):
    if is_aggregate(obj):
        return obj.to_html(index=False)
    return "<pre>" + html.escape(_table_notice(obj), quote=False) + "</pre>"


def _notebook_error_handler(shell, etype, value, tb, tb_offset=None):
    """IPython calls this for errors in cells. It must never raise, or IPython shows the original."""
    try:
        if isinstance(value, config.Stage1Error):
            text = f"{type(value).__name__}: {value}"
        else:
            text = "SafeError: " + safe_error_message(value, step="a notebook cell")
    except Exception:
        text = "SafeError: an error happened, and its details are hidden."
    stb = [text]
    try:
        shell._showtraceback(SafeError, SafeError(text), stb)
    except Exception:
        print(text, file=sys.stderr)
    return stb


# ---- writing --------------------------------------------------------------------------

def write_output(path, text):
    """Write text to a file inside OUTPUT_DIR and return its absolute path.

    A relative path is taken inside OUTPUT_DIR. Writes outside OUTPUT_DIR, or anywhere in
    the data folder, raise config.OutputPathError. Only text is written, so a table has to
    be formatted, from aggregates, before it's saved.
    """
    if not isinstance(text, str):
        raise OutputRuleError("write_output writes text only. Format the aggregate output as text first.")
    target = config.check_output_path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return target


def write_row_level(path, text):
    """Write row-level text, such as test predictions, inside ROW_LEVEL_DIR and return its absolute path.

    ROW_LEVEL_DIR stays in HDN, apart from OUTPUT_DIR, so copying OUTPUT_DIR never takes
    this file. A write outside ROW_LEVEL_DIR, inside OUTPUT_DIR, or in the data folder
    raises config.OutputPathError. Only text is written.
    """
    if not isinstance(text, str):
        raise OutputRuleError("write_row_level writes text only.")
    target = config.check_row_level_path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return target


# ---- helpers --------------------------------------------------------------------------

def _min_cell(min_cell):
    k = config.require("MIN_CELL") if min_cell is None else min_cell
    if not (isinstance(k, int) and not isinstance(k, bool) and k >= 1):
        raise OutputRuleError("min_cell must be a whole number of at least 1.")
    return k


def _count_array(values, name):
    arr = np.asarray(values, dtype=float)
    if arr.ndim != 1:
        raise OutputRuleError(f"{name} must be one-dimensional.")
    if arr.size and (not np.all(np.isfinite(arr)) or np.any(arr < 0) or np.any(arr != np.round(arr))):
        raise OutputRuleError(f"{name} must hold whole numbers of 0 or more.")
    return arr.astype(np.int64)


def _zero_or_at_least(count, k):
    return count == 0 or count >= k


def _count_cells(table, mask, n, events, k):
    n_sum = int(table[n].to_numpy()[mask].sum())
    cells = {n: n_sum if _zero_or_at_least(n_sum, k) else SUPPRESSED}
    if events is not None:
        ev_sum = int(table[events].to_numpy()[mask].sum())
        non = n_sum - ev_sum
        shown = n_sum == 0 or (cells[n] != SUPPRESSED and ev_sum >= k and non >= k)
        cells[events] = ev_sum if shown else SUPPRESSED
        cells["non_events"] = non if shown else SUPPRESSED
    return cells


def _label_cells(labels, text):
    return {c: (text if i == 0 else "") for i, c in enumerate(labels)}


def _rate(events, n):
    if isinstance(events, (int, np.integer)) and isinstance(n, (int, np.integer)):
        return round(int(events) / int(n), 4) if n else ""
    return SUPPRESSED if events == SUPPRESSED else ""


def _label(value):
    try:
        missing = pd.isna(value)
    except (TypeError, ValueError):
        missing = False
    return MISSING_LABEL if missing is True else value


def _readable_labels(table, by):
    for column in by:
        table[column] = [_label(v) for v in table[column]]
    order = sorted(range(len(table)), key=lambda i: tuple(_sort_key(table[c].iloc[i]) for c in by))
    return table.iloc[order].reset_index(drop=True)


def _sort_key(value):
    """Numbers in numeric order, then text, so labels 9 and 10 sort as numbers."""
    if isinstance(value, (int, float, np.number)) and not isinstance(value, (bool, np.bool_)):
        return (0, float(value), "")
    return (1, 0.0, str(value))


def _binary(series, name):
    values = pd.Series(series)
    if values.isna().any():
        raise OutputRuleError(f"Column {name} has missing values. Drop unlabelled rows before counting events.")
    if pd.api.types.is_bool_dtype(values):
        return values.astype(int).to_numpy()
    numeric = pd.to_numeric(values, errors="coerce")
    if numeric.isna().any() or not numeric.isin([0, 1]).all():
        raise OutputRuleError(f"Column {name} must hold only 0 and 1, or True and False.")
    return numeric.astype(int).to_numpy()


def _numeric(values, name):
    series = pd.Series(values)
    if not (pd.api.types.is_numeric_dtype(series) or pd.api.types.is_bool_dtype(series)):
        raise OutputRuleError(f"{name} must be numeric, but its dtype is {series.dtype}.")
    return series.to_numpy(dtype=float, na_value=np.nan)


def _check_quantiles(quantiles):
    qs = tuple(quantiles)
    if not qs or not all(isinstance(q, (int, float)) and not isinstance(q, bool) and 0 < q < 1 for q in qs):
        raise OutputRuleError("Minimum and maximum values are never shown, so quantiles must be strictly "
                              "between 0 and 1.")
    return qs


def _quantile_name(q):
    return f"p{100 * q:g}"


def _quantile_cells(values, qs, k):
    n = values.size
    cells = {}
    for q in qs:
        if n and n * q >= k - 1e-9 and n * (1 - q) >= k - 1e-9:   # the tolerance absorbs float rounding
            cells[_quantile_name(q)] = float(f"{float(np.quantile(values, q)):.6g}")
        else:
            cells[_quantile_name(q)] = SUPPRESSED
    return cells


def _require_columns(table, columns):
    missing = [str(c) for c in columns if c not in table.columns]
    if missing:
        raise OutputRuleError(f"Missing columns: {', '.join(missing)}.")


def _refuse_never_print(columns, role):
    blocked = {c.lower() for c in config.never_print_columns()}
    bad = [str(c) for c in columns if str(c).lower() in blocked]
    if bad:
        raise OutputRuleError(f"{', '.join(bad)} hold identifiers or free text, which are never printed, "
                              f"so they can't be used to {role}.")


def _column_names(columns):
    if columns is None:
        return []
    if isinstance(columns, pd.DataFrame):
        columns = columns.columns
    if isinstance(columns, str):
        return [columns]
    return [str(c) for c in columns]


def _join_limited(names):
    shown = list(names)[:_MAX_NAMES]
    extra = len(names) - len(shown)
    return ", ".join(shown) + (f", and {extra} more" if extra > 0 else "")


def _names_in_error(exc, columns):
    try:
        text = str(exc)
    except Exception:
        return []
    allowed = set(columns) | config.schema_column_names()
    tokens = set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", text))
    return sorted(tokens & allowed)


def _library_roots():
    paths = sysconfig.get_paths()
    roots = {os.path.abspath(paths[key]) for key in ("stdlib", "platstdlib", "purelib", "platlib") if key in paths}
    roots.update(os.path.abspath(p) for p in sys.path if "site-packages" in p or "dist-packages" in p)
    return tuple(root.rstrip(os.sep) + os.sep for root in roots)


def _error_location(tb):
    try:
        frames = traceback.extract_tb(tb) if tb is not None else []
    except Exception:
        return ""
    if not frames:
        return ""
    roots = _library_roots()
    chosen = next((f for f in reversed(frames) if not _is_library_frame(f.filename, roots)), frames[-1])
    return f"{os.path.basename(chosen.filename)} line {chosen.lineno} in {chosen.name}"


def _is_library_frame(path, roots):
    if path.startswith("<frozen") or path.endswith((".pyx", ".pxd", ".pxi")):
        return True
    if not os.path.isabs(path) and not path.startswith("<"):
        return True   # compiled extensions report bare relative file names
    return os.path.abspath(path).startswith(roots)
