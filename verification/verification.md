# Verification

**Overall status: NOT VERIFIED END TO END.** The Claude workspace could not run the pipeline against the real sources
(its network proxy blocks `apis.datos.gob.ar`, `api.bcra.gob.ar`, `indec.gob.ar` and `bcra.gob.ar` for shell access; see `refresh_run.log`).
So there are **no dashboard-side values** yet, and **no row below is marked PASS**.

What was possible: reading the source APIs through the WebFetch tool (a summarizing reader, not the raw API) on **2026-11-29 ~23:2x UTC**.
Those source readings are recorded below so that the first live pipeline run can be compared against them.
The WebFetch values are a secondary reading of the API response and should be re-checked in a browser (steps at the end).

## Per-series table

| # | Series | Date | Value on dashboard | Value on original source (URL; accessed) | Result |
|---|---|---|---|---|---|
| 1 | CPI (INDEC) | - | not available (series ID unresolved, pipeline not run live) | not retrieved | **NOT VERIFIED** (manual check below) |
| 2 | A 3500 / reference rate (BCRA var. 5), latest | 2026-11-27 | not available | 1600.8752 ARS/USD - `https://api.bcra.gob.ar/estadisticas/v4.0/monetarias/5?desde=2026-11-20&hasta=2026-11-30`; 2026-11-29 via WebFetch | **NOT VERIFIED** |
| 2 | same, historical | 2026-11-20 | not available | 1575.9572 - same URL | **NOT VERIFIED** |
| 3 | EMAE seasonally adjusted (`143.3_NO_PR_2004_A_31`), latest | 2026-08-01 | not available | 149.8907351965427 - `https://apis.datos.gob.ar/series/api/series/?ids=143.3_NO_PR_2004_A_31&start_date=2026-01-01&limit=100&format=json`; 2026-11-29 via WebFetch | **NOT VERIFIED** |
| 3 | same, historical | 2026-01-01 | not available | 155.81632390581464 - same URL | **NOT VERIFIED** |
| 3 | EMAE original series y/y | - | not available | series ID unresolved | **NOT VERIFIED** |
| 4 | Gross reserves (BCRA var. 1), latest | 2026-11-25 | not available | 48,748 USD m - `https://api.bcra.gob.ar/estadisticas/v4.0/monetarias/1?desde=2026-11-20&hasta=2026-11-30`; 2026-11-29 via WebFetch | **NOT VERIFIED** |
| 4 | same, historical | 2026-11-20 | not available | 49,367 USD m - same URL | **NOT VERIFIED** |
| 5 | Trade: exports / imports / balance (INDEC ICA) | - | not available | series IDs unresolved; the datos.gob.ar NCM totals seen ended Feb 2025 | **NOT VERIFIED** |
| 6 | Unemployment rate, 31 urban areas (INDEC EPH) | - | not available | series ID unresolved | **NOT VERIFIED** |
| 7 | TAMAR, private banks, TNA (BCRA var. 44), latest | 2026-11-26 | not available | 23.9375 % p.a. - `https://api.bcra.gob.ar/estadisticas/v4.0/monetarias/44?desde=2026-11-20&hasta=2026-11-30`; 2026-11-29 via WebFetch | **NOT VERIFIED** |
| 7 | same, historical | 2026-11-20 | not available | 23.75 - same URL | **NOT VERIFIED** |

## Computed series: hand recomputation

Not done. It needs real index levels, and the CPI index level and the trade series could not be retrieved. After the first live run, fill in:

* **CPI m/m** for month t: `(I_t / I_{t-1} - 1) x 100`, with `I_t`, `I_{t-1}` read from INDEC's historical table (https://www.indec.gob.ar/Nivel4/Tema/3/5/31). Compare to the dashboard table view (`index` and `mom_pct` columns).
* **CPI y/y**: `(I_t / I_{t-12} - 1) x 100`.
* **Trade 12-month rolling balance** at month t: sum over the 12 months ending at t of `(exports - imports)` from INDEC ICA; compare to `balance_12m`.
* **EMAE y/y**: `(O_t / O_{t-12} - 1) x 100` from the original-series index.
* **A 3500 monthly average**: arithmetic mean of the daily values in the month (the table view lists `monthly_avg` and `monthly_avg_n_obs`).

## What I need you to check manually

1. Run the workflow (Actions -> Refresh dashboard -> Run workflow) or `python -m pipeline.run` locally. Open the deployed page or `docs/index.html` via `python -m http.server -d docs`.
2. For each series, open the "Table view" and the source URL above in a browser, and compare the latest and one older date. Record the values here and mark PASS/FAIL.
3. Confirm on BCRA's page (https://www.bcra.gob.ar/tipo-cambio-referencia-comunicacion-a-3500-tcnpm/) that BCRA variable 5 ("Tipo de cambio mayorista de referencia" in the v4.0 catalog) equals the Com. A 3500 value for the same day, and the 1 Jan 2026 methodology note.
4. Confirm the IDs the pipeline resolved (`meta.series_id` in `docs/data/<series>.json`) for CPI, EMAE original, trade and unemployment; if the first run reports ambiguity or no match, use `tools/discover.py`.
5. Take the screenshot of the live dashboard showing the banner (both timestamps) and the per-series "Latest observation" table. Save it as `verification/dashboard_live.png`.

## Evidence in this folder

* `refresh_run.log` - the end-to-end run in the sandbox. It shows the **failure path** (7 x `error`, exit code 1, no refresh timestamp written) plus the output of the 17 unit tests, which pass.
* `LAYOUT_TEST_banner_synthetic_fixture_NOT_REAL_DATA.png` - a crop of the banner rendered from a **synthetic test fixture** (temp directory only) to check that both timestamps and the per-series latest-observation table render. Its dates and values are not real data and the file is not a verification screenshot.
