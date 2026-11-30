"""Transformations. All derived numbers are computed here from fetched levels; nothing is typed in by hand.

Formulas
    m/m %      = (I_t / I_{t-1}  - 1) * 100
    y/y %      = (I_t / I_{t-12} - 1) * 100
    12m sum    = sum of the last 12 monthly values (needs 12 consecutive months)
    monthly avg of a daily series = arithmetic mean of the observations inside the calendar month
"""
from __future__ import annotations

from datetime import datetime

import pandas as pd

from .common import iso_utc
from .fetch import FetchResult, MalformedResponseError


# --------------------------------------------------------------------------- pure formulas

def to_series(points: list[tuple[str, float]]) -> pd.Series:
    idx = pd.to_datetime([d for d, _ in points])
    return pd.Series([v for _, v in points], index=idx, dtype="float64")


def as_monthly(s: pd.Series, name: str) -> pd.Series:
    """Require month-start dates with no gaps; return a gap-free monthly series."""
    if not (s.index.day == 1).all():
        raise MalformedResponseError(f"{name}: expected month-start dates")
    full = pd.date_range(s.index[0], s.index[-1], freq="MS")
    if len(full) != len(s):
        missing = full.difference(s.index)
        raise MalformedResponseError(f"{name}: missing months {[d.strftime('%Y-%m') for d in missing[:6]]}")
    return s.asfreq("MS")


def pct_change(s: pd.Series, lag: int) -> pd.Series:
    """(x_t / x_{t-lag} - 1) * 100 on a gap-free regular series."""
    return (s / s.shift(lag) - 1.0) * 100.0


def mom(s: pd.Series) -> pd.Series:
    return pct_change(s, 1)


def yoy(s: pd.Series) -> pd.Series:
    return pct_change(s, 12)


def rolling_sum_12(s: pd.Series) -> pd.Series:
    return s.rolling(12, min_periods=12).sum()


def monthly_average(s: pd.Series) -> pd.DataFrame:
    g = s.groupby(s.index.to_period("M"))
    out = pd.DataFrame({"mean": g.mean(), "n_obs": g.count()})
    out.index = out.index.to_timestamp()
    return out


# --------------------------------------------------------------------------- packaging

def _frame(s: pd.Series, start: pd.Timestamp) -> dict:
    s = s[s.index >= start].dropna()
    return {"dates": [d.strftime("%Y-%m-%d") for d in s.index], "values": [round(float(v), 6) for v in s.values]}


TRANSFORM_TEXT = {
    "cpi": "m/m % and y/y % computed from the index levels (no rebasing). 12 extra months fetched so y/y starts in Jan 2019.",
    "fx": "Monthly average = mean of the daily A 3500 observations in the calendar month (levels otherwise as published).",
    "emae": "Seasonally adjusted index shown as published. y/y % computed from the ORIGINAL series index: (I_t / I_{t-12} - 1) x 100.",
    "level": "None: values as published.",
    "trade": "Balance = exports - imports; 12-month rolling balance = sum of the last 12 monthly balances.",
}


def transform_series(key: str, scfg: dict, fetched: dict[str, FetchResult], defaults: dict,
                     fetched_at: datetime) -> dict:
    """Return the processed object {key, meta, series:{name:{dates,values}}} for one indicator."""
    start = pd.Timestamp(defaults["sample_start"])
    kind = scfg["transform"]
    frames: dict[str, dict] = {}

    if kind == "cpi":
        idx = as_monthly(to_series(fetched["index"].points), "cpi index")
        frames = {"index": _frame(idx, start), "mom_pct": _frame(mom(idx), start), "yoy_pct": _frame(yoy(idx), start)}
    elif kind == "fx":
        daily = to_series(fetched["a3500"].points)
        avg = monthly_average(daily)
        frames = {"a3500": _frame(daily, start), "monthly_avg": _frame(avg["mean"], start),
                  "monthly_avg_n_obs": _frame(avg["n_obs"].astype(float), start)}
    elif kind == "emae":
        sa = as_monthly(to_series(fetched["sa"].points), "emae sa")
        orig = as_monthly(to_series(fetched["original"].points), "emae original")
        frames = {"sa_index": _frame(sa, start), "original_index": _frame(orig, start),
                  "yoy_pct_original": _frame(yoy(orig), start)}
    elif kind == "level":
        name = next(iter(fetched))
        s = to_series(fetched[name].points) * float(scfg.get("scale", 1))   # e.g. proportion -> percent
        if scfg["frequency"] == "monthly":
            s = as_monthly(s, key)
        frames = {"level": _frame(s, start)}
    elif kind == "trade":
        x = as_monthly(to_series(fetched["exports"].points), "exports")
        m = as_monthly(to_series(fetched["imports"].points), "imports")
        both = pd.concat({"x": x, "m": m}, axis=1).dropna()
        both = as_monthly(both["x"], "exports∩imports").to_frame("x").join(both["m"])
        bal = both["x"] - both["m"]
        frames = {"exports": _frame(both["x"], start), "imports": _frame(both["m"], start),
                  "balance": _frame(bal, start), "balance_12m": _frame(rolling_sum_12(bal), start)}
    else:
        raise MalformedResponseError(f"unknown transform {kind!r}")

    if not any(f["dates"] for f in frames.values()):
        raise MalformedResponseError(f"{key}: transform produced no data in the sample period")

    latest_by = {k: f["dates"][-1] for k, f in frames.items() if f["dates"] and not k.endswith("n_obs")}
    primary = scfg["display"]["panels"][0]["traces"][0]["series"]
    meta = {
        "key": key,
        "name": scfg["name"],
        "group": scfg["group"],
        "units": scfg["units"],
        "frequency": scfg["frequency"],
        "source_org": scfg["source_org"],
        "source_name": scfg["source_name"],
        "source_url": scfg["source_url"],
        "access_layer": scfg["access"],
        "transformation": TRANSFORM_TEXT[kind] if not (kind == "level" and scfg.get("scale", 1) != 1) else
        f"Multiplied by {scfg['scale']}: the source publishes a proportion (e.g. 0.079) and the chart shows percent.",
        "series_id": {name: fr.series_id for name, fr in fetched.items()},
        "series_info": {name: fr.info for name, fr in fetched.items()},
        "latest_observation": latest_by.get(primary) or max(latest_by.values()),
        "latest_by_series": latest_by,
        "rows": {k: len(f["dates"]) for k, f in frames.items()},
        "display": scfg["display"],
        "notes": scfg.get("notes", []),
        "fetched_at_utc": iso_utc(fetched_at),
    }
    return {"key": key, "meta": meta, "series": frames}


def tidy_rows(processed: dict) -> list[tuple[str, str, float]]:
    return [(d, name, v) for name, f in processed["series"].items() for d, v in zip(f["dates"], f["values"])]
