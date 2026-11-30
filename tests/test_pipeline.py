"""Unit tests. Numbers here are synthetic fixtures for the tests only; they never reach the dashboard."""
import json
from datetime import date, datetime, timezone

import pandas as pd
import pytest

from pipeline import fetch as F
from pipeline import transform as T
from pipeline.run import run_pipeline


# ------------------------------------------------------------------ (a) formulas on a known example

def _monthly(values, start="2018-01-01"):
    idx = pd.date_range(start, periods=len(values), freq="MS")
    return pd.Series(values, index=idx, dtype="float64")


def test_mom_known_example():
    s = _monthly([100.0, 102.0, 104.04])
    out = T.mom(s)
    assert pd.isna(out.iloc[0])
    assert out.iloc[1] == pytest.approx(2.0)
    assert out.iloc[2] == pytest.approx(2.0)


def test_yoy_known_example():
    s = _monthly([100.0] * 12 + [110.0, 121.0])       # 14 months
    out = T.yoy(s)
    assert out.iloc[:12].isna().all()                  # undefined for the first 12 months
    assert out.iloc[12] == pytest.approx(10.0)         # 110 / 100 - 1
    assert out.iloc[13] == pytest.approx(21.0)         # 121 / 100 - 1


def test_rolling_sum_requires_12_months():
    s = _monthly([10.0] * 11 + [20.0])
    out = T.rolling_sum_12(s)
    assert out.iloc[:11].isna().all()
    assert out.iloc[11] == pytest.approx(10.0 * 11 + 20.0)


def test_monthly_average_and_counts():
    idx = pd.to_datetime(["2026-01-02", "2026-01-05", "2026-02-02"])
    out = T.monthly_average(pd.Series([100.0, 110.0, 200.0], index=idx))
    assert out.loc["2026-01-01", "mean"] == pytest.approx(105.0)
    assert out.loc["2026-01-01", "n_obs"] == 2
    assert out.loc["2026-02-01", "mean"] == pytest.approx(200.0)


def test_gap_in_monthly_series_is_rejected():
    s = _monthly([1.0, 2.0, 4.0])
    s = s.drop(s.index[1])
    with pytest.raises(F.MalformedResponseError):
        T.as_monthly(s, "x")


# ------------------------------------------------------------------ (b) fails loudly on an empty response

def test_validate_points_rejects_empty_and_all_null():
    with pytest.raises(F.EmptyResponseError):
        F.validate_points([], "s", 1)
    with pytest.raises(F.EmptyResponseError):
        F.validate_points([["2026-01-01", None]], "s", 1)


def test_validate_points_rejects_malformed():
    with pytest.raises(F.MalformedResponseError):
        F.validate_points([["2026-01-01", "abc"]], "s", 1)
    with pytest.raises(F.MalformedResponseError):
        F.validate_points([["2026-01-01", 1], ["2026-01-01", 2]], "s", 1)   # duplicate date
    with pytest.raises(F.MalformedResponseError):
        F.validate_points([["2026-01-01", 1]], "s", 5)                      # too few rows


def test_datos_empty_data_raises(monkeypatch):
    info = {"field": {"id": "X.1", "title": "t", "units": "u", "frequency": "R/P1M"}, "dataset": {"title": "d"}}

    def fake_get(url, params=None, session=None, **kw):
        if url.endswith("/search/"):
            return {"data": [info]}
        return {"data": [], "count": 0}

    monkeypatch.setattr(F, "get_json", fake_get)
    with pytest.raises(F.EmptyResponseError):
        F.fetch_datos("https://x", {"id": "X.1"}, date(2019, 1, 1), 12)


def test_bcra_empty_detalle_raises(monkeypatch):
    cat = [{"idVariable": 1, "descripcion": "Reservas internacionales", "unidadExpresion": "En millones de USD",
            "periodicidad": "D"}]
    monkeypatch.setattr(F, "get_json", lambda *a, **k: {"results": [{"idVariable": 1, "detalle": []}]})
    with pytest.raises(F.EmptyResponseError):
        F.fetch_bcra("https://x", {"bcra_id": 1}, date(2019, 1, 1), date(2026, 1, 1), 1, catalog=cat)


def test_bcra_parses_both_shapes():
    a = F._bcra_rows({"results": [{"idVariable": 1, "detalle": [{"fecha": "2026-01-02", "valor": 5.0}]}]})
    b = F._bcra_rows({"results": [{"idVariable": 1, "fecha": "2026-01-02", "valor": 5.0}]})
    assert a == b == [("2026-01-02", 5.0)]
    with pytest.raises(F.MalformedResponseError):
        F._bcra_rows({"results": [{"unexpected": 1}]})


def test_discover_requires_exactly_one_match(monkeypatch):
    def cand(i):
        return {"field": {"id": i, "title": "ipc", "units": "Índice", "frequency": "R/P1M"}, "dataset": {"title": "d"}}
    monkeypatch.setattr(F, "get_json", lambda *a, **k: {"data": [cand("A"), cand("B")]})
    with pytest.raises(F.ResolveError):
        F.resolve_datos_id("https://x", {"discover": {"q": "ipc", "title_regex": "ipc"}})
    monkeypatch.setattr(F, "get_json", lambda *a, **k: {"data": []})
    with pytest.raises(F.ResolveError):
        F.resolve_datos_id("https://x", {"discover": {"q": "ipc"}})


# ------------------------------------------------------------------ pipeline behaviour

CFG = {
    "defaults": {"sample_start": "2019-01-01", "warmup_months": 12, "min_rows": 2},
    "apis": {},
    "series": {
        "lvl": {"name": "Level", "group": "external", "source_org": "BCRA", "source_name": "s", "source_url": "u",
                "access": "bcra_api_v4", "frequency": "daily", "units": "u", "transform": "level",
                "lag_warning_days": 10, "components": {"level": {}},
                "display": {"panels": [{"y_title": "u", "traces": [{"series": "level", "label": "L"}]}]}},
    },
}
NOW = datetime(2026, 11, 29, 9, 0, tzinfo=timezone.utc)


def good_fetcher(cfg, scfg, comp, today):
    pts = [("2026-11-24", 1.0), ("2026-11-25", 2.0), ("2026-11-26", 3.0)]
    return F.FetchResult(pts, "ID1", {"url": "fixture"}, {"fixture": True}, {})


def empty_fetcher(cfg, scfg, comp, today):
    raise F.EmptyResponseError("fixture: empty response")


def test_pipeline_fails_loudly_on_empty_and_keeps_last_good(tmp_path):
    assert run_pipeline(tmp_path, CFG, good_fetcher, NOW, echo=lambda *_: None) == 0
    good = (tmp_path / "data/processed/lvl.json").read_text()
    code = run_pipeline(tmp_path, CFG, empty_fetcher, NOW, echo=lambda *_: None)
    assert code == 1                                                         # exits non-zero
    assert (tmp_path / "data/processed/lvl.json").read_text() == good        # last good data kept
    status = json.loads((tmp_path / "data/status.json").read_text())
    assert status["series"]["lvl"]["status"] == "stale"
    assert "stale" in (tmp_path / "logs/refresh.log").read_text()


def test_series_with_no_prior_data_is_error_not_empty_file(tmp_path):
    assert run_pipeline(tmp_path, CFG, empty_fetcher, NOW, echo=lambda *_: None) == 1
    assert not (tmp_path / "data/processed/lvl.json").exists()
    assert json.loads((tmp_path / "data/status.json").read_text())["series"]["lvl"]["status"] == "error"


# ------------------------------------------------------------------ (c) timestamps only on success

def test_refresh_timestamp_written_only_on_success(tmp_path):
    refresh = tmp_path / "data/refresh.json"
    assert run_pipeline(tmp_path, CFG, empty_fetcher, NOW, echo=lambda *_: None) == 1
    assert not refresh.exists()                                              # failure: no timestamp

    assert run_pipeline(tmp_path, CFG, good_fetcher, NOW, echo=lambda *_: None) == 0
    first = json.loads(refresh.read_text())
    assert first["utc"] == "2026-11-29T09:00:00Z"
    assert first["buenos_aires"].startswith("2026-11-29 06:00:00")           # UTC-3

    later = datetime(2026, 11, 30, 9, 0, tzinfo=timezone.utc)
    assert run_pipeline(tmp_path, CFG, empty_fetcher, later, echo=lambda *_: None) == 1
    assert json.loads(refresh.read_text()) == first                          # failed run leaves it untouched


def test_timestamp_not_written_if_build_fails(tmp_path):
    def bad_build(root):
        raise RuntimeError("boom")
    assert run_pipeline(tmp_path, CFG, good_fetcher, NOW, build_fn=bad_build, echo=lambda *_: None) == 1
    assert not (tmp_path / "data/refresh.json").exists()


def test_latest_observation_is_separate_from_refresh_time(tmp_path):
    run_pipeline(tmp_path, CFG, good_fetcher, NOW, echo=lambda *_: None)
    meta = json.loads((tmp_path / "data/processed/lvl.json").read_text())["meta"]
    assert meta["latest_observation"] == "2026-11-26"
    assert meta["fetched_at_utc"] == "2026-11-29T09:00:00Z"
    assert meta["series_id"] == {"level": "ID1"}


def test_bcra_newest_first_order_is_sorted(monkeypatch):
    cat = [{"idVariable": 1, "descripcion": "Reservas internacionales", "unidadExpresion": "En millones de USD",
            "periodicidad": "D"}]
    payload = {"metadata": {"resultset": {"count": 3, "offset": 0, "limit": 1000}},
               "results": [{"idVariable": 1, "detalle": [{"fecha": "2026-11-25", "valor": 3.0},
                                                        {"fecha": "2026-11-24", "valor": 2.0},
                                                        {"fecha": "2026-11-20", "valor": 1.0}]}]}
    monkeypatch.setattr(F, "get_json", lambda *a, **k: payload)
    res = F.fetch_bcra("https://x", {"bcra_id": 1}, date(2019, 1, 1), date(2026, 11, 30), 1, catalog=cat)
    assert [d for d, _ in res.points] == ["2026-11-20", "2026-11-24", "2026-11-25"]


def test_scale_converts_proportion_to_percent(tmp_path):
    import copy
    cfg = copy.deepcopy(CFG)
    cfg["series"]["lvl"]["scale"] = 100
    def prop(cfg_, scfg, comp, today):
        return F.FetchResult([("2026-11-24", 0.075), ("2026-11-25", 0.079)], "ID1", {}, {}, {})
    assert run_pipeline(tmp_path, cfg, prop, NOW, echo=lambda *_: None) == 0
    d = json.loads((tmp_path / "data/processed/lvl.json").read_text())
    assert d["series"]["level"]["values"] == pytest.approx([7.5, 7.9])
    assert "Multiplied by 100" in d["meta"]["transformation"]
