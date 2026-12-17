# Decision log

One line per decision: date, what, why. Anything unverified is marked "pending".

- 2026-11-30 · Spain first (native 15-min OMIE is an open niche and the data needs no
  token); Switzerland later, accumulating data with the daily pipeline.
- 2026-11-30 · Architecture: hourly model on the full history + intra-hour shape learned
  from the 15-min data (like Baptiste251001/fr-day-ahead-price-forecasting).
- 2026-11-30 · Processed data in git (small parquet) so the daily GitHub Actions pipeline
  does not have to rebuild the history; raw files outside git.
- 2026-11-30 · Everything in UTC internally; delivery day in Madrid time.
- 2026-11-30 · Verified: in `marginalpdbc` column 5 is PT and column 6 is ES. The yearly
  means of column 6 match those published for Spain (2022: 167.52; 2023: 87.10;
  2024: 63.04 EUR/MWh).
- 2026-11-30 · OMIE publishes yearly zips up to 2022; from 2023 onwards the backfill
  downloads daily files. Switch to 15 min confirmed in the data on 01/10/2025 (96 periods;
  92 and 100 on DST-change days).
- Pending · Day 2025-10-30 is missing from OMIE (the daily file could not be downloaded).
- 2026-11-30 · Storage: Parquet in `data/processed/` + DuckDB for SQL queries, with no
  database server (free and works on GitHub Actions).
- 2026-11-30 · Agent organisation: Research (one-off), Data, Modeling and Critic (fresh
  session per PR), each owning its folders. Details in `docs/agents.md`.
- 2026-11-30 · Every forecast is stored with `published_at_utc` so that what was available
  at 12:00 CET on D-1 can be filtered.
- 2026-11-30 · Research: model order naive → backtest → hourly LEAR (asinh, ensemble of
  windows) → intra-hour shape (Lasso on the quarter's deviation) → exogenous inputs →
  conformal/QRA intervals → LightGBM + median → DNN. Main metric rMAE against the naive,
  DM on the mean daily loss. Details in `docs/research/literature-review.md`.
- Pending · Actual publication time of the ESIOS forecasts (demand, wind, solar) for D:
  decides whether D's or D-1's are used (in France the TSO's wind/solar comes out after
  gate closure).
- 2026-11-30 · Auction cutoff = 12:00 **Madrid time** on D-1 (11:00 UTC in winter,
  10:00 UTC in summer), stricter in summer than a fixed "12:00 CET"
  (`aem.data.availability.cutoff_utc`).
- 2026-11-30 · Verified: OMIE's 2025-10-30 only exists as `marginalpdbc_20251030.3`
  (.1 and .2 return 404). `download_day` now tries .1, .2 and .3; the day is in the
  parquet with OMIE data. If a day is missing, `omie fill-gaps` fills it from ENTSO-E
  (`source = "entsoe"`).
- 2026-11-30 · Verified: ENTSO-E A44 for ES returns, besides the day-ahead auction
  (`contract_MarketAgreement.type` A01), the intraday auctions IDA1-3 (A07, position
  1-3). Only A01 is stored. With that filter ENTSO-E's ES and PT prices match OMIE on all
  100,155 periods of 2019-2026 (max. diff. 0.00); without it, the ES price came from an
  IDA since 01/10/2025.
- 2026-11-30 · ENTSO-E only returns the latest version of each forecast: `published_at_utc`
  is the EU Regulation 543/2013 deadline (upper bound). D+1 load: 10:00 Madrid on D-1
  (Art. 6.1.b, 2 h before gate closure). D+1 wind/solar: 17:00 on D-1 (Art. 14.1.d) → **not
  available** for D. Prices: 13:00 on D-1 (Art. 12, 1 h after closure). Actuals (load,
  generation, flows): end of period + 1 h.
- 2026-11-30 · Verified (probe, 30/11 15:44 UTC = 16:44 Madrid): the D+1 load forecast was
  already out (96 quarters) and the D+1 wind/solar was **not yet** (0 points). The daily
  probe (07:30, 08:30, 09:30 UTC) will keep collecting evidence in
  `data/processed/entsoe_publication_probe.csv`.
- 2026-11-30 · Verified: ENTSO-E ES switches from 60 to 15 min for load, wind/solar and
  generation in mid-2022, for ES-FR flows in 2023 and for ES-PT in 2025. The schema
  stores `resolution_min` per row.
- 2026-11-30 · Known ENTSO-E gaps: actual load and generation on 29/04/2025 (the day after
  the blackout), the FR price on 21/11/2026 (the API does not have it) and 14-23 scattered
  days of the wind/solar forecast. They are not filled.
- 2026-11-30 · Weather: Open-Meteo Previous Runs, model `ecmwf_ifs025`, 12 points in Spain
  (config). Archive since 04/02/2024 (day-1) and 05/02/2024 (day-2). `published_at_utc =
  valid time − 24·N h + 10 h` (the model's real delay is still to be confirmed). With
  N=2 all of D is available at 12:00 on D-1; with N=1, only the first hours. ~3 % of hours
  have no 100 m wind or radiation. Reanalysis and the Historical Forecast API ruled out
  because of leakage.
- 2026-11-30 · ENTSO-E and weather parquets are stored per month
  (`data/processed/<source>_<dataset>/YYYY-MM.parquet`) so the daily commit does not
  rewrite the whole history. Actual generation is wide (`<technology>_mw`) and without the
  technologies that are always 0 in ES. Total ~33 MB.
- 2026-11-30 · **Corrects** the line above on wind/solar: the deadline is **18:00**
  Brussels time on D-1 (Art. 14.2.d of EU Regulation 543/2013; the UK retained text says
  17:00, which is where I got confused). Still not available for D.
- 2026-11-30 · **Corrects** the actuals (load, generation, flows): "end of period + 1 h" is
  the legal deadline, it is not verified and REE revises actuals after validating them
  (the API only returns the latest version). Until verified, a conservative bound is used:
  a day of actuals counts as published at 01:00 Madrid on the next day, so forecasting D
  can only use up to D-2. `probe` now also records today's actual load (last published
  period) and stores the values it saw in `data/processed/entsoe_probe_snapshots/` to
  measure the delay and the revisions.
- 2026-11-30 · Weather: Open-Meteo gives `shortwave_radiation` as the mean of the hour
  before the timestamp. It is stored aligned with the delivery hour (row `t` carries
  timestamp `t+1 h`) and `published_at_utc` adds 1 more hour for that reason.
- 2026-11-30 · OMIE: versions are tried from highest to lowest (.3, .2, .1), and the raw
  file keeps the version in its name. If there are several, the highest is used.
- 2026-12-01 · Modeling: walk-forward backtest with a cutoff at 12:00 Madrid on D-1
  (`available_as_of`). OMIE prices for D are considered published at **13:00 Madrid on
  D-1** (conservative bound; OMIE publishes around 12:45-13:00, not verified to the
  minute): to forecast D the latest day of prices is D-1. Periods approved by Gerard:
  15-min test 2025-12-01 to 2026-11-30; hourly test from 2024-01-01, 2023 for validation
  (LEAR) and 2022 as stress. rMAE against `naive_similar_day`.
- 2026-12-01 · Modeling: the naives match by Madrid clock time. Gap of the 23 h day →
  last earlier period; repeated hour of a 25 h reference day → first occurrence. Result:
  in ES, D-1 beats the similar day (rMAE 0.87 at 15 min and hourly).
- 2026-12-01 · Modeling: our own hourly LEAR with `sklearn.LassoLarsIC` instead of
  `epftoolbox` (which drags in TensorFlow). 23/25 h days normalised to 24 hours using only
  that day's data (gap = mean of hours 01 and 03; repeated hour = mean). When
  `n <= p + 1` (56 and 84-day windows) the AIC noise variance comes from regressing each
  hour on the same hour of D-1. Windows longer than the history use what is available.
  Hourly test result 2024-2026: rMAE 0.715 (D-1: 0.875).
- 2026-12-09 · Repo translated to English for visibility (docs, comments, docstrings, log
  messages). Entries above are faithful translations of the original Spanish lines.
- 2026-12-09 · Data pipeline: GitHub ran the scheduled ingest workflows **8 to 13 hours
  late** (checked against the Actions run history 2026-12-02..09: e.g. the 07:30 UTC
  ENTSO-E probe ran at 19:42-21:30 UTC, the 12:30 UTC OMIE run at 23:40 UTC), so every
  "pre gate-closure" probe since 2026-12-04 was really taken after 12:00 Madrid. The
  three per-source workflows are replaced by one hourly `data-pipeline.yml` that only
  downloads datasets that are due (`aem.data.pipeline`), and the probe runs on any hourly
  run that lands between 07:00 and 12:00 Madrid.
- 2026-12-09 · Data quality: `aem.data.quality` checks every processed dataset on every
  run (schema, duplicates, DST-aware completeness in minutes, resolution policy, ranges,
  recent nulls, freshness in Madrid time, published_at < delivery for forecasts, OMIE vs
  ENTSO-E prices, flatlines, late revisions against git). Historical gaps found in the
  first audit are listed with a reason in `configs/data_quality.yaml`; any new gap fails
  the run. The 28-29/04/2025 blackout days are missing in ENTSO-E actuals and flows.
- 2026-12-09 · Verified with the probe CSV: the ENTSO-E load forecast for D+1 changes
  after it is first published (three different value hashes for 2026-12-09 between 19:42
  and 21:30 UTC on 2026-12-08). The API only returns the last version, so the stored
  `entsoe_load_forecast` can hold values revised after the 12:00 cut-off. Modeling should
  treat it as a small leak risk until the probe snapshots measure the size of the change.
- 2026-12-09 · Live forecast: every morning at 08:00 UTC (retry 09:00) the workflow
  `forecast-daily.yml` forecasts tomorrow with every model in `src/aem/models/registry.py`,
  before the gate closure (12:00 Madrid of D-1; at 09:00 UTC in summer there is still 1 h
  of margin). Forecasts are stored write-once in `results/live/forecasts/`, one parquet per
  model and day, and scored after every OMIE ingest. rMAE is computed pairwise against
  `naive_similar_day` (periods both forecast), so adding a model never changes the others'
  scores. Nothing is back-filled: the live scoreboard starts on 2026-12-10.
- 2026-12-09 · **Corrects** the line above: the live forecast runs at 07:17 UTC with retries
  at 08:17 and 08:47 (GitHub delays `:00` crons the most). If a model cannot forecast, the
  job runs the OMIE update itself and retries. The clock is checked again before each file
  is written, and `ci.yml` fails any PR or push that modifies a stored forecast.
- 2026-12-09 · **Corrects** the two lines above on timing: GitHub started this repo's
  scheduled runs 8-13 h late, so the live forecast now runs **hourly at minute 47** (and
  after every data-pipeline run) and forecasts every delivery day whose gate is still open
  (tomorrow and the day after), with only the models not stored yet. A model whose inputs
  for D are not published yet must raise `InsufficientHistoryError` and is retried next
  hour; a missing model fails the run only within 3 h of the gate. The job no longer runs
  the OMIE update itself (the hourly data pipeline does).
- 2026-12-09 · Modeling: audit of the merged LEAR and backtest (and of open PR #9, intra-hour
  shape). No leakage found: every model gets the history filtered by `available_as_of`,
  `check_no_leakage` runs every day, models also drop D and later themselves, and a shock
  test on real data (prices of D and later × −30, 2026-11-20) leaves `lear_load`, `lgbm`
  and `mlp` forecasts unchanged. Window lengths, lags and network/boosting settings are
  fixed a priori from the literature; nothing is tuned on 2023 or on the test yet.
- 2026-12-09 · Modeling: the ENTSO-E load forecast for D (published 10:00 Madrid on D-1) is
  the first exogenous input (`lear_load`, `lgbm`, `mlp`). A delivery day only enters if
  **all** its rows were published before the cutoff of the target day
  (`aem.features.exog.AsOfDailyMatrix`). If the load forecast for D is missing the models
  raise `InsufficientHistoryError` (no silent fallback); the live job retries hourly.
- 2026-12-09 · Modeling: `lgbm` and `mlp` use a 728-day window and are retrained every 7
  days (inputs rebuilt daily); LEAR variants stay on daily recalibration. `lgbm` predicts
  quantiles 0.1/0.5/0.9 and its point forecast is the median. The `ensemble` is the median
  of `lear_load`, `lgbm` and `mlp`, chosen a priori.
- 2026-12-09 · Modeling: following the Data finding above (the stored ENTSO-E load forecast
  is the last version and can include revisions made after the 12:00 cutoff), the backtest
  gains of `lear_load`, `lgbm`, `mlp` and `ensemble` over `lear_prices` are **provisional**:
  part of them could come from those revisions. Live forecasts are not affected (they only
  see what is in the parquet at run time). To be re-measured once the probe snapshots give
  the size of the revisions; `lear_prices` (rMAE 0.715) is unaffected.
- 2026-12-09 · Modeling (after the Critic review of PR 13): the backtest load forecast is the
  latest ENTSO-E version, not the one that existed at the cutoff. Revisions after the cutoff
  measured at 0.24-0.82 % mean absolute against the first probe snapshot. Sensitivity
  (LEAR, 2025-12 to 2026-11, MAE): no load 18.96, stored 18.58, stored + revision-sized
  noise 18.56, actual load 18.42. The load gain stands; this replaces the "provisional"
  wording above. LightGBM intervals stay out of the daily report until conformal
  recalibration. The `mlp` stays in the ensemble: removing it after seeing the test would
  make the ensemble result no longer out-of-sample.
- 2026-12-09 · ESIOS verified with real downloads from GitHub Actions (key in GitHub
  Secrets): API `api.esios.ree.es/indicators/<id>` with header `x-api-key`; values carry
  `datetime_utc` and `geo_id` (8741 = Península). REE's day-ahead forecasts are 1775
  (demand), 1777 (wind) and 1779 (solar PV): hourly, MW, `values_updated_at` 10:50 Madrid
  on D-1 with all of D+1 already present, so they are available before the 12:00 gate.
  Stored in `esios_forecast_d1` with `published_at_utc` = 11:00 Madrid on D-1 (observed
  10:50 plus a margin). The 15-minute indicators 460/541/542 are rolling (460 was rewritten
  at 11:21) and are not stored, to avoid post-gate values. An hourly `esios probe`
  (08:00-20:00 Madrid) records `values_updated_at` and a hash of the D+1 values to confirm
  the publication time and detect changes after the gate.
- 2026-12-09 · As-of snapshots (asked by the PR 13 review): the hourly ESIOS probe keeps
  the D+1 values it sees in `esios_forecast_d1_snapshots/` with `published_at_utc` =
  observation time, next to the existing ENTSO-E `entsoe_probe_snapshots/`.
  `aem.data.snapshots.as_of` picks the last copy before a day's gate. Pre-gate ENTSO-E
  load-forecast copies exist only for the days the probe ran before 12:00 (the late
  GitHub runs missed most of them); from now on the hourly schedule takes up to 5 a day.
- 2026-12-09 · **Corrects** the ESIOS line above (Critic review of PR 15): the 10:50
  publication time was seen once, and ESIOS returns only the latest version of each value.
  `esios_forecast_d1` is therefore marked `vintage = latest` and
  `published_rule = rule_d-1_11:00_latest_version`: its history (all of it before
  2026-12-09) may hold re-runs made after the gate, a small and still unmeasured revision
  risk; the same holds for the ENTSO-E forecast datasets. Copies observed before the gate
  are `vintage = observed` in the snapshot tables, read with `aem.data.snapshots.as_of`,
  which only accepts a full day with no empty value. Two extra pipeline runs at 11:05 and
  11:35 Madrid (cron `5,35 9,10 * * *` UTC) aim to take one such copy every day.
- 2026-12-15 · Data pipeline: GitHub runs the hourly schedule only 1-3 times a day, so the D+1 load forecast (counted as published 10:00 Madrid) was often not ingested before the 12:00 gate and the quarter-hour models skipped the day. A scheduled run landing 06:00-10:05 Madrid now waits until 10:05 and re-dispatches the pipeline (job `wait-for-load-forecast`). Chosen by Gerard over an external scheduler.
- 2026-12-17 · Gerard: forecasting is native quarter-hourly from now on (96 steps), trained
  only on 15-min data (from 2025-10-01). The hourly stack (LEAR, LightGBM, MLP, ensemble,
  28-day profile) moves to `src/aem/legacy/` and leaves the live run. New models in
  `aem.models.qh` use same-clock-quarter lags (D-1, D-2, D-7) and the ESIOS D+1 demand /
  wind / solar forecasts of D, filtered per day by `published_at_utc` < gate. Checked with
  real data: ESIOS stored forecasts vs ENTSO-E actual generation give wind nMAE 17 % and
  solar 21 % (2025-10 to 2026-12), so the stored series are forecasts, not actuals; the
  6 days with snapshots match the stored values exactly.
