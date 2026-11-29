# Argentina macro dashboard (INDEC and BCRA)

Guiding question: *Is Argentina's disinflation durable, and at what cost to growth, jobs and external stability?*
The dashboard presents data and notes only (no editorial conclusions). Primary sources only: INDEC and BCRA
(INDEC series are fetched through the datos.gob.ar Series de Tiempo API as an access layer; every chart names INDEC or BCRA as the original source).
No news, social media or parallel ("blue") rates.

## What each chart shows

| Group | Chart | Source | Frequency | Units / convention |
|---|---|---|---|---|
| Disinflation | CPI national: y/y % and m/m % | INDEC | monthly | Index Dec 2016=100. m/m = (I_t/I_t-1 - 1)x100, y/y = (I_t/I_t-12 - 1)x100, computed here from index levels; 12 extra months fetched so y/y starts Jan 2019 |
| Growth and jobs | EMAE: seasonally adjusted index (panel 1) and y/y % of the original series (panel 2) | INDEC | monthly | Index 2004=100. Latest value is preliminary and revised |
| Growth and jobs | Unemployment rate, 31 urban areas (step chart) | INDEC, EPH | quarterly | % of economically active population |
| External and monetary | Wholesale reference exchange rate (Com. A 3500), daily and monthly average | BCRA | daily | ARS per 1 USD; a rise = peso depreciation. Methodology change on 1 Jan 2026 annotated (from the brief; confirm on BCRA's page) |
| External and monetary | Gross international reserves | BCRA | daily | USD millions, provisional |
| External and monetary | Trade balance: monthly, and 12-month rolling (two panels); exports/imports in the table view | INDEC, ICA | monthly | USD millions. Balance = X - M; 12m = sum of the last 12 balances |
| External and monetary | TAMAR, private banks | BCRA API v4.0 | daily | % per annum, nominal annual rate (TNA) |

Under every chart: units, frequency, source (clickable), transformation, latest observation date, series ID, retrieval time. All of it is read from the data JSON (`meta` object per series), none is hardcoded in the page.
The banner shows two separate things: **Last successful refresh** (UTC + Buenos Aires; written only when the whole pipeline succeeds) and, per series, **Latest observation**.

## Run locally

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m pytest -q                 # unit tests
python -m pipeline.run              # fetch -> transform -> build; exit code 0 only if everything succeeded
python -m http.server -d docs 8000  # open http://localhost:8000
```

## How the refresh works

1. `pipeline/fetch.py` downloads raw data (retries with exponential backoff; TLS verification is never disabled). Raw responses are saved to `data/raw/<series>__<component>.json` with the fetch timestamp.
2. `pipeline/transform.py` computes m/m, y/y, rolling sums and monthly averages and writes tidy `data/processed/<series>.json` + `.csv` (each JSON has the `meta` object the UI reads).
3. `pipeline/build.py` writes the static site into `docs/` (Plotly is vendored; no CDN, no backend). `pipeline/run.py` copies the JSON the page reads into `docs/data/`.
4. **Keep-last-good:** if a fetch fails, returns an empty/malformed response, or an ID no longer matches the catalog, the old processed data is left untouched, the series is marked `stale` (or `error` if it never had data), the error is logged, and the run **exits non-zero**. Empty data never overwrites good data.
5. `logs/refresh.log` gets one line per series per run: UTC time, series, rows, latest observation, status (ok/stale/error).
6. `data/refresh.json` (the "last successful refresh") is written **only** if every series is ok and the build succeeded. A run where the source released nothing new still succeeds and just moves that timestamp.
7. `.github/workflows/refresh.yml` runs this daily at 09:00 UTC and on manual dispatch, commits `data/`, `docs/`, `logs/`, deploys `docs/` to GitHub Pages, and fails the run (in a final job) if the pipeline reported any problem. Enable Pages with source "GitHub Actions" in the repo settings.

A series whose latest observation is older than `lag_warning_days` in the config is flagged "source lag" in the UI (it does not fail the run).

## First live run: IDs to confirm

IDs are never guessed. They are either fixed in `config/series.yaml` (found in the API catalogs) or discovered by a search rule that must match **exactly one** series; otherwise the series fails loudly and lists the candidates. `meta.series_id` records the IDs actually used.

* Fixed: BCRA variables 1 (reserves), 5 (reference rate), 44 (TAMAR, TNA); datos.gob.ar `143.3_NO_PR_2004_A_31` (EMAE seasonally adjusted).
* Discovered at run time (need confirmation on the first run): CPI national index level, EMAE original series, trade exports/imports totals, EPH unemployment total. If a rule matches 0 or >1 series, run
  `python tools/discover.py datos "<query>"` (or `bcra "<regex>"`), pick the ID from the output and put it as `id:` in the component.
* The datos.gob.ar mirror can lag INDEC. The trade series seen during planning ended in Feb 2025; if the resolved trade series is lagging, point the component at a fresher INDEC ICA series (or add an INDEC-file adapter, see below).

## Add a series

1. Add an entry under `series:` in `config/series.yaml` (name, group, source, URL, units, frequency, `access`, `components` with `id`/`bcra_id` or a `discover` rule, `transform`, `display.panels`, notes).
2. If it needs a new calculation, add a `transform` branch in `pipeline/transform.py` and a test in `tests/`.
3. Run `python -m pipeline.run`. The page picks it up through `docs/data/manifest.json` (group titles are in `pipeline/build.py`).
4. To support a new data provider/format, add an `access` adapter in `pipeline/fetch.py` returning a `FetchResult`.

## Layout

`config/` series definitions · `pipeline/` fetch, transform, build, run · `data/raw|processed` · `docs/` site · `logs/` · `tests/` · `tools/discover.py` · `verification/` evidence.
