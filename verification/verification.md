# Verification

Dashboard: https://zhuoli376.github.io/argentina-dashboard/
Dashboard values were read from the deployed JSON files (`/data/<series>.json`, cache-busted) and source values from the source APIs,
both on **2026-11-30 about 02:40 UTC** (2026-11-29 evening Buenos Aires), via the WebFetch tool.

**Honest scope.**
* BCRA series are compared with the **BCRA API v4.0**, which is BCRA's own data service.
* INDEC series are compared with the **datos.gob.ar Series de Tiempo API**, the access layer the pipeline uses. This checks the pipeline (fetch, parse, transform), **not** the access layer against INDEC's own tables. The INDEC page cross-checks are listed as manual steps below. I could not open INDEC's Excel tables or PDFs.
* WebFetch is a summarizing reader, so values were requested at full precision but should be spot-checked in a browser.

## 1. Timestamps (banner)

| Item | Value |
|---|---|
| Last successful refresh (`data/refresh.json`) | 2026-11-30T02:36:09Z = 2026-11-29 23:36:09 -03 (Buenos Aires) |
| Pipeline run (`status.json`, `all_ok`) | 2026-11-30T02:36:09Z, all_ok = true, 7 of 7 series ok |
| Earlier failed runs | `refresh.json` was not written (banner said "never"), as designed |

## 2. Per-series comparison

| # | Series (ID) | Date | Dashboard | Original source (URL) | Result |
|---|---|---|---|---|---|
| 1 | CPI index (`148.3_INIVELNAL_DICI_M_26`) | 2026-10-01 | 12785.9321 | 12785.9321 - `https://apis.datos.gob.ar/series/api/series/?ids=148.3_INIVELNAL_DICI_M_26&start_date=2025-08-01&limit=100&format=json` | PASS (access layer) |
| 1 | CPI index | 2020-01-01 | 289.8299 | 289.8299 - same API, `start_date=2019-01-01&end_date=2020-01-01` | PASS (access layer) |
| 2 | A 3500 / reference rate (BCRA var. 5) | 2026-11-27 | 1600.8752 | 1600.8752 - `https://api.bcra.gob.ar/estadisticas/v4.0/monetarias/5?desde=2026-11-20&hasta=2026-11-30` | PASS |
| 2 | same | 2026-11-20 | 1575.9572 | 1575.9572 - same URL | PASS |
| 2 | monthly average, Nov 2026 (16 obs) | 2026-11-01 | 1564.310662 | not recomputed (needs all 16 daily values) | NOT VERIFIED |
| 3 | EMAE seasonally adjusted (`143.3_NO_PR_2004_A_31`) | 2026-08-01 | 149.890735 | 149.8907351965427 - `https://apis.datos.gob.ar/series/api/series/?ids=143.3_NO_PR_2004_A_31&start_date=2026-01-01&limit=100&format=json` | PASS (access layer; dashboard rounds to 6 dp) |
| 3 | same | 2026-07-01 | 149.791895 | 149.79189486575558 - same API | PASS (access layer) |
| 3 | EMAE original (`143.3_NO_PR_2004_A_21`) | 2026-08-01 | 147.753196 | 147.75319588401308 - `https://apis.datos.gob.ar/series/api/series/?ids=143.3_NO_PR_2004_A_21&start_date=2025-06-01&limit=100&format=json` | PASS (access layer) |
| 4 | Gross reserves (BCRA var. 1), USD m | 2026-11-25 | 48748 | 48748 - `https://api.bcra.gob.ar/estadisticas/v4.0/monetarias/1?desde=2026-11-20&hasta=2026-11-30` | PASS |
| 4 | same | 2026-11-20 | 49367 | 49367 - same URL | PASS |
| 5 | Exports (`74.3_IET_0_M_16`), USD m | 2026-09-01 | 10035.975188 | 10035.97518802 - `https://apis.datos.gob.ar/series/api/series/?ids=74.3_IET_0_M_16,74.3_IIT_0_M_25&start_date=2025-10-01&limit=100&format=json` | PASS (access layer) |
| 5 | Imports (`74.3_IIT_0_M_25`), USD m | 2026-09-01 | 7059.501178 | 7059.50117814 - same API | PASS (access layer) |
| 5 | Exports / imports | 2026-07-01 | 8853.859533 / 6755.731447 | 8853.85953346 / 6755.73144682 - same API | PASS (access layer) |
| 6 | Unemployment (`45.2_ECTDT_0_T_33`) | 2026-04-01 | **0.079 shown as "%"** | 0.079 (a proportion) - `https://apis.datos.gob.ar/series/api/series/?ids=45.2_ECTDT_0_T_33&start_date=2025-10-01&limit=100&format=json` | **FAIL: unit scale** (see section 4) |
| 7 | TAMAR, private banks, TNA (BCRA var. 44) | 2026-11-26 | 23.9375 | 23.9375 - `https://api.bcra.gob.ar/estadisticas/v4.0/monetarias/44?desde=2026-11-20&hasta=2026-11-30` | PASS |
| 7 | same | 2026-11-20 | 23.75 | 23.75 - same URL | PASS |

## 3. Computed series: hand recomputation from source levels

| Series | Arithmetic | Hand result | Dashboard | Result |
|---|---|---|---|---|
| CPI m/m, 2026-10 | 12785.9321 / 12514.1508 - 1 = 0.0217179 | 2.17179 % | 2.171792 | PASS |
| CPI y/y, 2026-10 | 12785.9321 / 9603.8623 - 1 = 0.3313323 (9603.8623 = Oct 2025) | 33.13323 % | 33.13323 | PASS |
| CPI m/m, 2020-01 | 289.8299 / 283.4442 - 1 = 0.0225289 | 2.25289 % | 2.252895 | PASS |
| EMAE y/y (original), 2026-08 | 147.75319588 / 150.37619426 - 1 = -0.0174429 | -1.74429 % | -1.744291 | PASS |
| EMAE y/y (original), 2026-07 | 151.51213834 / 153.77116990 - 1 = -0.0146909 | -1.46909 % | -1.469087 | PASS |
| Trade balance, 2026-09 | 10035.97518802 - 7059.50117814 | 2976.47401 | 2976.47401 | PASS |
| Trade 12-month rolling balance, 2026-09 | sum of the 12 monthly balances Oct 2025 .. Sep 2026 (computed from the 12 source rows) | 26472.158537 | 26472.158537 | PASS |

## 4. Defect found by this verification

Unemployment is published by the access layer as a proportion (0.079), while the dashboard labelled it "% of economically active population". Fixed in code: `scale: 100` in `config/series.yaml` and a unit test, so the chart will show 7.9 (and 10.1 for 2019-01-01). **This fix takes effect only after the patch is pushed and the workflow is re-run; until then row 6 stays FAIL.**

## 5. Still to check by hand (not done here)

1. INDEC's own tables against the dashboard for CPI (https://www.indec.gob.ar/Nivel4/Tema/3/5/31), EMAE (https://www.indec.gob.ar/uploads/informesdeprensa/emae_10_263A9DC1ED2B.pdf), trade (https://www.indec.gob.ar/ftp/ica_digital/ica_d_11_262BEEC7410A/) and EPH (https://www.indec.gob.ar/Nivel4/Tema/4/31/58). Record one latest and one older value each.
2. That `45.2_ECTDT_0_T_33` is the total of the 31 urban areas, and that the date 2026-04-01 is the quarter starting April 2026 (the 2019-01-01 value, 10.1 %, is consistent with Q1 2019, but confirm).
3. On BCRA's page (https://www.bcra.gob.ar/tipo-cambio-referencia-comunicacion-a-3500-tcnpm/): that variable 5 equals Com. A 3500 for the same days, and the 1 Jan 2026 methodology note.
4. The A 3500 monthly average and the first-date value (2019-01-02: 37.9333) against BCRA daily data.
5. Screenshot of the live dashboard banner (both timestamps) saved as `verification/dashboard_live.png`.
