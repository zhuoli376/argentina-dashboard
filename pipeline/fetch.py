"""Fetch raw data from datos.gob.ar (access layer for INDEC) and the BCRA monetary statistics API v4.0.

Rules enforced here:
  * No data values are ever invented; everything returned comes from an API response.
  * IDs are never guessed: either fixed in config (found in the API catalog) or discovered by a search
    that must return exactly one candidate.
  * An empty / malformed response raises, it never returns an empty frame.
"""
from __future__ import annotations

import math
import re
import time
from dataclasses import dataclass, field
from datetime import date, datetime

import requests

USER_AGENT = "argentina-dashboard/1.0 (research; contact: repo owner)"


class FetchError(Exception):
    """Any failure to obtain good data."""


class EmptyResponseError(FetchError):
    pass


class MalformedResponseError(FetchError):
    pass


class ResolveError(FetchError):
    pass


@dataclass
class FetchResult:
    points: list[tuple[str, float]]          # (ISO date, value), strictly increasing, no nulls
    series_id: str                            # ID actually used
    request: dict                             # what was requested (url + params), for the raw file
    raw: object                               # raw payload (kept in /data/raw)
    info: dict = field(default_factory=dict)  # catalog info about the series (title, units, ...)


# --------------------------------------------------------------------------- HTTP

def get_json(url: str, params: dict | None = None, session: requests.Session | None = None,
             retries: int = 5, backoff: float = 2.0, timeout: float = 60.0):
    """GET JSON with exponential backoff on network errors, 429 and 5xx. TLS verification stays ON."""
    sess = session or requests.Session()
    last: Exception | None = None
    for attempt in range(retries):
        try:
            resp = sess.get(url, params=params, timeout=timeout, headers={"User-Agent": USER_AGENT})
            if resp.status_code == 429 or resp.status_code >= 500:
                raise FetchError(f"HTTP {resp.status_code} from {url}")
            if resp.status_code != 200:
                # 4xx other than 429 will not improve with retries
                raise MalformedResponseError(f"HTTP {resp.status_code} from {url}: {resp.text[:200]}")
            try:
                return resp.json()
            except ValueError as exc:
                raise MalformedResponseError(f"Non-JSON body from {url}: {resp.text[:200]}") from exc
        except MalformedResponseError:
            raise
        except (requests.RequestException, FetchError) as exc:
            last = exc
            if attempt < retries - 1:
                time.sleep(backoff * (2 ** attempt))
    raise FetchError(f"GET {url} failed after {retries} attempts: {last}")


# --------------------------------------------------------------------------- validation

def validate_points(points: list, name: str, min_rows: int) -> list[tuple[str, float]]:
    """Drop null values, then require: non-empty, enough rows, finite numbers, strictly increasing dates."""
    if not points:
        raise EmptyResponseError(f"{name}: empty response")
    clean: list[tuple[str, float]] = []
    for item in points:
        try:
            d, v = item[0], item[1]
        except (TypeError, IndexError, KeyError) as exc:
            raise MalformedResponseError(f"{name}: bad row {item!r}") from exc
        if v is None:
            continue
        try:
            fv = float(v)
            datetime.strptime(str(d)[:10], "%Y-%m-%d")
        except (TypeError, ValueError) as exc:
            raise MalformedResponseError(f"{name}: unparseable row {item!r}") from exc
        if not math.isfinite(fv):
            raise MalformedResponseError(f"{name}: non-finite value in row {item!r}")
        clean.append((str(d)[:10], fv))
    if not clean:
        raise EmptyResponseError(f"{name}: response contained only null values")
    if len(clean) < min_rows:
        raise MalformedResponseError(f"{name}: only {len(clean)} valid rows (< {min_rows})")
    dates = [d for d, _ in clean]
    if any(b <= a for a, b in zip(dates, dates[1:])):
        raise MalformedResponseError(f"{name}: dates not strictly increasing / duplicated")
    return clean


# --------------------------------------------------------------------------- datos.gob.ar

def _first(d: dict, *keys, default=None):
    for k in keys:
        if isinstance(d, dict) and d.get(k) not in (None, ""):
            return d[k]
    return default


def _candidate_info(item: dict) -> dict:
    f = item.get("field", {}) or {}
    ds = item.get("dataset", {}) or {}
    return {
        "id": _first(f, "id"),
        "title": _first(f, "title"),
        "units": _first(f, "units"),
        "frequency": _first(f, "frequency", "periodicity") or _first(item, "frequency"),
        "dataset_title": _first(ds, "title"),
        "start": _first(f, "time_index_start"),
        "end": _first(f, "time_index_end"),
    }


def _matches(info: dict, rule: dict) -> bool:
    def rx(key, val):
        return bool(re.search(rule[key], str(val or ""), flags=re.I)) if key in rule else True
    freq_ok = (rule.get("frequency") is None) or (info.get("frequency") == rule["frequency"])
    return (rx("title_regex", info["title"]) and rx("dataset_regex", info["dataset_title"])
            and rx("units_regex", info["units"]) and freq_ok)


def datos_search(base: str, query: str, session=None, limit: int = 100, pages: int = 3) -> list[dict]:
    out: list[dict] = []
    for page in range(pages):
        payload = get_json(f"{base}/search/", {"q": query, "limit": limit, "start": page * limit}, session)
        data = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(data, list):
            raise MalformedResponseError("datos.gob.ar search: missing 'data' list")
        out.extend(_candidate_info(i) for i in data)
        if len(data) < limit:
            break
    return out


def resolve_datos_id(base: str, comp: dict, session=None) -> tuple[str, dict]:
    """Return (series_id, info). Fixed `id` is verified against the catalog; `discover` must match exactly one."""
    if "id" in comp:
        sid = comp["id"]
        # The search endpoint matches text, not IDs: look the series up with its configured query.
        q = (comp.get("expect") or {}).get("q", sid)
        cands = [c for c in datos_search(base, q, session) if c["id"] == sid]
        if not cands:
            raise ResolveError(f"configured datos.gob.ar id {sid!r} not found in the series catalog")
        info = cands[0]
        rule = comp.get("expect", {})
        if rule and not _matches(info, rule):
            raise ResolveError(f"id {sid!r} no longer matches expected metadata {rule}: {info}")
        return sid, info
    rule = comp["discover"]
    allc = datos_search(base, rule["q"], session)
    cands = [c for c in allc if c["id"] and _matches(c, rule)]
    if len(cands) != 1:
        show = cands
        if not show:   # help the human: list near misses (same dataset + frequency, title rule ignored)
            loose = {k: v for k, v in rule.items() if k not in ("title_regex", "units_regex")}
            show = [c for c in allc if c["id"] and _matches(c, loose)]
        listing = "; ".join(f"{c['id']} [{c['title']} | {c['dataset_title']} | {c['frequency']} | ends {c['end']}]"
                            for c in show[:12]) or "none"
        if not cands and show:
            listing = "NEAR MISSES: " + listing
        raise ResolveError(f"discover rule {rule['q']!r} matched {len(cands)} series (need exactly 1): {listing}")
    return cands[0]["id"], cands[0]


def fetch_datos(base: str, comp: dict, start: date, min_rows: int, session=None) -> FetchResult:
    sid, info = resolve_datos_id(base, comp, session)
    params = {"ids": sid, "start_date": start.isoformat(), "limit": 1000, "format": "json"}
    payload = get_json(f"{base}/series/", params, session)
    if not isinstance(payload, dict) or "data" not in payload:
        raise MalformedResponseError(f"{sid}: response has no 'data'")
    if payload.get("count", 0) > 1000:
        raise MalformedResponseError(f"{sid}: more than 1000 rows; pagination not implemented")
    pts = validate_points(payload["data"], sid, min_rows)
    return FetchResult(pts, sid, {"url": f"{base}/series/", "params": params}, payload, info)


# --------------------------------------------------------------------------- BCRA v4.0

def bcra_catalog(base: str, session=None) -> list[dict]:
    """Full variable catalog (paginated if the API paginates)."""
    items: list[dict] = []
    offset = 0
    while True:
        payload = get_json(f"{base}/monetarias", {"limit": 1000, "offset": offset}, session)
        results = payload.get("results") if isinstance(payload, dict) else None
        if not isinstance(results, list) or not results:
            raise MalformedResponseError("BCRA catalog: missing or empty 'results'")
        items.extend(results)
        total = (((payload.get("metadata") or {}).get("resultset")) or {}).get("count", len(items))
        offset += len(results)
        if offset >= total:
            return items


def _bcra_rows(payload) -> list[tuple[str, float]]:
    """Accept both v4.0 shape (results[0].detalle[]) and a flat results[] of {fecha, valor}."""
    results = payload.get("results") if isinstance(payload, dict) else None
    if not isinstance(results, list):
        raise MalformedResponseError("BCRA data: missing 'results'")
    rows = []
    for r in results:
        if isinstance(r, dict) and isinstance(r.get("detalle"), list):
            rows.extend((x.get("fecha"), x.get("valor")) for x in r["detalle"])
        elif isinstance(r, dict) and "fecha" in r:
            rows.append((r.get("fecha"), r.get("valor")))
        else:
            raise MalformedResponseError(f"BCRA data: unexpected result item {str(r)[:120]}")
    return rows


def fetch_bcra(base: str, comp: dict, start: date, end: date, min_rows: int, session=None,
               catalog: list[dict] | None = None) -> FetchResult:
    vid = comp["bcra_id"]
    catalog = catalog if catalog is not None else bcra_catalog(base, session)
    entry = next((c for c in catalog if c.get("idVariable") == vid), None)
    if entry is None:
        raise ResolveError(f"BCRA idVariable {vid} not in the v4.0 catalog")
    exp = comp.get("expect", {})
    if "descripcion_regex" in exp and not re.search(exp["descripcion_regex"], entry.get("descripcion", ""), re.I):
        raise ResolveError(f"BCRA {vid}: description {entry.get('descripcion')!r} != {exp['descripcion_regex']!r}")
    if "unidad_regex" in exp and not re.search(exp["unidad_regex"], entry.get("unidadExpresion", ""), re.I):
        raise ResolveError(f"BCRA {vid}: unit {entry.get('unidadExpresion')!r} != {exp['unidad_regex']!r}")
    if "periodicidad" in exp and entry.get("periodicidad") != exp["periodicidad"]:
        raise ResolveError(f"BCRA {vid}: periodicity {entry.get('periodicidad')!r} != {exp['periodicidad']!r}")

    rows: list = []
    raw_pages: list = []
    offset = 0
    while True:
        params = {"desde": start.isoformat(), "hasta": end.isoformat(), "limit": 1000, "offset": offset}
        payload = get_json(f"{base}/monetarias/{vid}", params, session)
        raw_pages.append(payload)
        page = _bcra_rows(payload)
        rows.extend(page)
        total = (((payload.get("metadata") or {}).get("resultset")) or {}).get("count", len(rows))
        offset += len(page)
        if not page or offset >= total:
            break
    rows = sorted((r for r in rows if r[0] is not None), key=lambda r: str(r[0]))   # API returns newest first
    pts = validate_points(rows, f"BCRA {vid}", min_rows)
    request = {"url": f"{base}/monetarias/{vid}", "desde": start.isoformat(), "hasta": end.isoformat()}
    return FetchResult(pts, str(vid), request, raw_pages, {"catalog_entry": entry})


# --------------------------------------------------------------------------- dispatcher

def fetch_component(cfg: dict, series_cfg: dict, comp_name: str, today: date, session=None,
                    bcra_cat: list[dict] | None = None) -> FetchResult:
    """Fetch one component. `cfg` is the whole config (for API bases and defaults)."""
    d = cfg["defaults"]
    sample_start = date.fromisoformat(d["sample_start"])
    start = sample_start
    if series_cfg.get("warmup"):
        months = d["warmup_months"]
        start = date(sample_start.year - months // 12, sample_start.month, 1)
    comp = series_cfg["components"][comp_name]
    if series_cfg["access"] == "datos_gob_ar":
        return fetch_datos(cfg["apis"]["datos"], comp, start, d["min_rows"], session)
    if series_cfg["access"] == "bcra_api_v4":
        return fetch_bcra(cfg["apis"]["bcra"], comp, start, today, d["min_rows"], session, bcra_cat)
    raise ResolveError(f"unknown access layer {series_cfg['access']!r}")
