"""Pipeline orchestrator: fetch -> transform -> (build) with keep-last-good semantics.

Exit code 0 only if EVERY series refreshed OK and the site build succeeded.
`data/refresh.json` (the "last successful refresh" timestamp) is written only in that case.
"""
from __future__ import annotations

import csv
import shutil
import sys
import traceback
from datetime import date, datetime
from pathlib import Path

import requests

from . import fetch as F
from .common import (ROOT, iso_ba, iso_utc, load_config, log_refresh, read_json, utc_now,
                     write_json_atomic)
from .transform import tidy_rows, transform_series


class LiveFetcher:
    """Default fetcher; caches the BCRA catalog (or its failure) so it is requested once per run."""

    def __init__(self):
        self.session = requests.Session()
        self._cat = None
        self._cat_err: Exception | None = None

    def __call__(self, cfg, scfg, comp_name, today: date):
        cat = None
        if scfg["access"] == "bcra_api_v4":
            if self._cat_err:
                raise self._cat_err
            if self._cat is None:
                try:
                    self._cat = F.bcra_catalog(cfg["apis"]["bcra"], self.session)
                except Exception as exc:  # cache the failure; do not hammer the API per series
                    self._cat_err = exc
                    raise
            cat = self._cat
        return F.fetch_component(cfg, scfg, comp_name, today, self.session, cat)


def _write_raw(root: Path, key: str, comp: str, res: F.FetchResult, when: datetime) -> None:
    write_json_atomic(root / "data" / "raw" / f"{key}__{comp}.json", {
        "fetched_at_utc": iso_utc(when), "series_id": res.series_id, "request": res.request, "payload": res.raw})


def _write_processed(root: Path, key: str, processed: dict) -> None:
    write_json_atomic(root / "data" / "processed" / f"{key}.json", processed)
    path = root / "data" / "processed" / f"{key}.csv"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["date", "series", "value"])
        w.writerows(tidy_rows(processed))


def sync_site_data(root: Path) -> None:
    """Copy the JSON the UI reads into docs/data/ (the UI never hardcodes values or metadata)."""
    dst = root / "docs" / "data"
    dst.mkdir(parents=True, exist_ok=True)
    for p in [*(root / "data" / "processed").glob("*.json"), *(root / "data" / "processed").glob("*.csv")]:
        shutil.copy2(p, dst / p.name)
    for name in ("status.json", "refresh.json"):
        src = root / "data" / name
        if src.exists():
            shutil.copy2(src, dst / name)


def run_pipeline(root: Path = ROOT, cfg: dict | None = None, fetcher=None, now: datetime | None = None,
                 build_fn=None, echo=print) -> int:
    cfg = cfg or load_config(root / "config" / "series.yaml")
    fetcher = fetcher or LiveFetcher()
    now = now or utc_now()
    today = now.date()
    logfile = root / "logs" / "refresh.log"
    prev_status = read_json(root / "data" / "status.json", {}).get("series", {})
    status: dict[str, dict] = {}
    all_ok = True

    def log(series, rows, latest, st, msg=""):
        echo(log_refresh(logfile, now, series, rows, latest, st, msg))

    for key, scfg in cfg["series"].items():
        prev = prev_status.get(key, {})
        have_processed = (root / "data" / "processed" / f"{key}.json").exists()
        try:
            fetched = {}
            for comp in scfg["components"]:
                res = fetcher(cfg, scfg, comp, today)
                if not res.points:                      # belt and braces: never accept an empty result
                    raise F.EmptyResponseError(f"{key}/{comp}: fetcher returned no points")
                fetched[comp] = res
            processed = transform_series(key, scfg, fetched, cfg["defaults"], now)
            for comp, res in fetched.items():
                _write_raw(root, key, comp, res, now)
            _write_processed(root, key, processed)
            latest = processed["meta"]["latest_observation"]
            lag = (today - date.fromisoformat(latest)).days
            lagging = lag > scfg.get("lag_warning_days", 10**6)
            status[key] = {"status": "ok", "message": "", "last_good_fetch_utc": iso_utc(now),
                           "latest_observation": latest, "lag_days": lag, "lagging": lagging,
                           "rows": sum(processed["meta"]["rows"].values())}
            log(key, status[key]["rows"], latest, "ok", f"lagging: {lag} days behind" if lagging else "")
        except Exception as exc:  # keep last good data; mark stale (or error if there never was any)
            all_ok = False
            st = "stale" if have_processed else "error"
            msg = f"{type(exc).__name__}: {exc}"
            status[key] = {"status": st, "message": msg[:600],
                           "last_good_fetch_utc": prev.get("last_good_fetch_utc"),
                           "latest_observation": prev.get("latest_observation"),
                           "lag_days": prev.get("lag_days"), "lagging": prev.get("lagging", False),
                           "rows": prev.get("rows")}
            log(key, prev.get("rows"), prev.get("latest_observation"), st, msg[:300])
            echo("".join(traceback.format_exception_only(type(exc), exc)).strip())

    write_json_atomic(root / "data" / "status.json", {"run_utc": iso_utc(now), "all_ok": all_ok, "series": status})

    build_ok = True
    if build_fn is not None:
        try:
            sync_site_data(root)
            build_fn(root)
        except Exception as exc:
            build_ok = False
            log("build", None, None, "error", f"{type(exc).__name__}: {exc}")

    if all_ok and build_ok:
        # Timestamp is written ONLY here: the whole pipeline finished successfully.
        write_json_atomic(root / "data" / "refresh.json", {"utc": iso_utc(now), "buenos_aires": iso_ba(now)})
        sync_site_data(root)
        log("pipeline", None, None, "ok", "last successful refresh written")
        return 0
    sync_site_data(root)
    log("pipeline", None, None, "error", "refresh timestamp NOT updated")
    return 1


def main() -> int:
    try:
        from .build import build as build_fn
    except ImportError:
        build_fn = None
    return run_pipeline(build_fn=build_fn)


if __name__ == "__main__":
    sys.exit(main())
