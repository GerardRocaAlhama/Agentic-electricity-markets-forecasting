# Literature review: which models to try and how to evaluate them

Research agent · 2026-11-30. Goal: Spain's day-ahead price (OMIE, ES zone) at 15 min, with
an hourly model trained since 2019 and an intra-hour shape model trained on the ~14 months
of 15-min data (since 01/10/2025). References are numbered in
[§5](#5-references). Anything I could not check at the source is marked
**(unverified)**.

## 1. Summary

1. The standard starting point in EPF is **LEAR** (LASSO-regularised ARX, 24 regressions,
   one per hour) against a **similar-day naive**; it is cheap, robust and reproducible with
   `epftoolbox` [1][2].
2. In Lago et al.'s open benchmark, a **DNN** (MLP with TPE-tuned hyperparameters) beats
   LEAR in all 5 markets, but costs up to ~100 times more compute [1][3].
3. Averaging LEAR trained on **several calibration windows** (short ones of 56–84 days and
   long ones of 2–4 years) is more robust than picking a window a priori [1][4].
4. The **asinh transform** (variance stabilisation) is the default choice: it copes with
   zero and negative prices, which already occur in Spain [1][5].
5. **Gradient boosting** (LightGBM) wins in some studies with short windows [9], but it
   does not extrapolate outside the training range: in France it was worse than the naive
   in 2021–2022 (rMAE 1.21 over the whole period) and only helped inside an ensemble [10].
6. For **15 min** there is almost no day-ahead literature: the only concrete precedent is
   [10], which forecasts the hourly level and then the **deviation of each quarter from
   its hour's mean** with a Lasso trained only on 15-min data. It cut the shape error by
   27% and the rMAE from 0.83 to 0.81.
7. **Probabilistic**: the cheapest competitive option is to post-process LEAR (conformal,
   QRA, IDR); LEAR + post-processing matched or beat DDNN-JSU in Germany and Spain [6][7][8].
8. **Foundation models** (Chronos, TimesFM, Moirai) zero-shot are on par with simple
   models, not above them [11]; only TabPFN consistently beat the benchmarks [12].
9. LSTM/TCN/Transformer: in what I reviewed there is no evidence they beat DNN+LEAR for
   day-ahead; NBEATSx improves "up to 5%" over established methods [13]. Low priority.
10. The most common leak is using forecasts published **after** the 12:00 D-1 gate closure
    (e.g. the TSO's wind/solar on ENTSO-E): in [10] it inflated the MAE by 8%.

## 2. Model table

"Fits in Actions" = daily recalibration on a free GitHub Actions runner (6 h per job
limit; qualitative estimate, **unverified** with our own measurement).

| Model | Idea | Data needed | Cost / fits in Actions? | Published result |
|---|---|---|---|---|
| Similar-day naive | Same hour 1 week earlier (Mon, Sat, Sun) or 1 day earlier (rest) | Prices only | None · yes | Denominator of the rMAE [1] |
| LEAR | Linear ARX, 247 inputs (prices D-1, D-2, D-3, D-7; 2 exogenous forecasts for D, D-1, D-7; day dummies), asinh, λ by LARS+AIC, daily recalibration | Prices + demand and renewables forecasts | Low (seconds per day and window) · yes | Best single rMAE 0.43–0.65 depending on market [1] |
| LEAR-ens / WAW | Mean (or mean weighted by recent error) of LEAR with windows 56, 84, 1092, 1456 days | Same | 4× LEAR · yes | LEAR-ens significantly better than each LEAR [1]; averaged windows more robust [4] |
| DNN (epftoolbox) | 4-layer MLP, 24 outputs, hyperparameters and features by TPE (1,500 iter.), ensemble of 4 | Same | Search ~1 day on a laptop (once); daily retrain · tight | Best single rMAE 0.40–0.60; DNN-ens best of all on the GW test [1] |
| LightGBM | Boosted trees on lags + regressors | Same | Low–medium · yes | Best in Greece/Belgium/Ireland with 45–60-day windows [9]; rMAE 1.21 in FR 2021–26 because of the crisis, better in an ensemble since 2023 [10] |
| Ensemble (median) | Median of LEAR + trees | Same | Sum of the parts · yes | Best model in FR every year 2023–2025 [10] |
| Intra-hour shape | Lasso on each quarter's deviation from its hour's mean | 15-min prices + sub-hourly forecasts | Very low · yes | Shape error from 7.6 to 5.5 EUR/MWh (−27%) in FR [10] |
| LEAR + conformal / QRA / IDR | Quantiles from LEAR's past errors | Past point forecasts | Low · yes | LEAR-Ave with better CRPS than DDNN-JSU (DE 2021: 3.97 vs 5.40) [8] |
| DDNN-JSU | Network with a Johnson SU distribution output | Same | Medium–high · tight | Beats LASSO and DNN+QRA in Germany [7] |
| NBEATSx | Basis-expansion network with exogenous inputs | Same | High (GPU advisable) · doubtful | "Up to 5%" better than established methods [13] |
| Zero-shot foundation models | Chronos, TimesFM, Moirai, TabPFN | Series only (TabPFN accepts exogenous) | CPU inference possible; large weights · doubtful | On par with MSTL [11]; TabPFN −12% CRPS in ES vs DDNN-JSU [12] |

## 3. Recommended order for this repo

Each step is a Modeling PR reviewed by the Critic. Steps 1–3 only need OMIE.

1. Hourly and 15-min **naive** (same quarter, D-1 or D-7 with the similar-day rule).
   It is the rMAE denominator for everything else [1].
2. **Backtest + metrics** as in §4. Without this there is no way to know whether anything
   wins.
3. **Hourly price-only LEAR** (no exogenous inputs yet), asinh and an ensemble of windows
   56/84/728/1456 days, daily recalibration [1][4]. Hourly target after 01/10/2025: the
   mean of the 4 quarters [10].
4. **Intra-hour shape** (`intrahour.py`) as in [10]: Lasso on the quarter's deviation from
   the hourly mean, with position in the hour, the same quarter's deviation on D-1 and its
   7 and 28-day mean, and the slope of the hourly forecast around the hour. Compare
   against "repeat the hour in the 4 quarters" and against "mean profile of the last
   28 days". Weekly retraining.
5. **LEAR with exogenous inputs** as Data delivers ESIOS/ENTSO-E/Open-Meteo with
   `published_at_utc`: forecast demand, forecast wind and solar, and later the gas price.
   Each variable with its no-leakage test.
6. **Intervals**: per-quarter conformal with the errors of the last 60 days [10], and
   QRA/IDR on LEAR [6][8]. Cheap and useful for the daily report.
7. **LightGBM + median ensemble** with LEAR. Watch out for 2022 (and the Iberian gas price
   cap mechanism, 2022–2023, dates **unverified**): try a normalised target or also report
   from 2023 [10].
8. **epftoolbox DNN** as the literature's "strong" model [1]. Hyperparameter search once,
   locally, on a validation period before the test; on Actions only retraining (weekly if
   daily does not fit).
9. Optional, only if there is time: DDNN-JSU [7], TabPFN [12], NBEATSx [13]. I do not
   recommend LSTM: in what I reviewed I found no result that justifies its cost over DNN.

## 4. Backtest protocol and pitfalls to watch

**Protocol**

- Information cutoff: 12:00 CET on D-1. Every variable is requested "as of" that cutoff.
- Rolling window with **daily recalibration** for LEAR [1][3]; weekly is acceptable for
  the intra-hour shape and for expensive models, if documented.
- **Test of at least 1 year, ideally 2** [1][3]. Proposal: 2023 validation (to choose
  hyperparameters) and hourly test from 2024-01-01 to today, with a per-year table
  (including 2022 as a stress test, outside the selection).
- 15-min test: from the end of the first shape training (e.g. 2025-12-01, after ~8 weeks)
  to today. It is less than a year: report it as such.
- Metrics: MAE, RMSE, **rMAE against the naive** (main metric) [1][3]; sMAPE only as a
  supplement (unstable with prices near 0). At 15 min, also the shape MAE (deviation from
  the hourly mean) [10].
- **Diebold–Mariano** on the mean daily loss (errors within a day are correlated) [10], or
  multivariate Giacomini–White as in [1]. Same dates and quarters for every model.
- Intervals: empirical coverage, width and Winkler/CRPS, not just the nominal level [8][10].
- Every result in `results/` with commit, period and configuration.

**Pitfalls (list for the Critic)**

1. Wind/solar/demand forecasts for D published **after** 12:00 on D-1 (in FR, the TSO's
   wind/solar comes out ~16:15) [10]. For ESIOS the actual publication time of each
   indicator is **unverified**: a Data task.
2. Using actual values for D (generation, demand, observed temperature) instead of
   forecasts; actuals only with a lag ≥ a full D-1 published before the cutoff.
3. Scalers, asinh medians/MAD or λ fitted on test data.
4. Choosing hyperparameters, windows or features by looking at the test period [1].
5. Lags misaligned between UTC and local time, and 23/25-hour days (92/100 quarters).
6. Centred features that look at D+1 (e.g. slope at the last hour of the day) [10].
7. Hourly price built wrongly after the switch to 15 min (on ENTSO-E the hourly query
   returned the first quarter, not the mean) [10].
8. Comparing models over different periods or quarters, or dropping hard days.
9. Foundation models pre-trained on data that includes the test period [12].

## 5. References

1. Lago, Marcjasz, De Schutter, Weron (2021). Forecasting day-ahead electricity prices: A
   review of state-of-the-art algorithms, best practices and an open-access benchmark.
   *Applied Energy* 293. https://arxiv.org/abs/2008.08004 · code:
   https://github.com/jeslago/epftoolbox
2. Weron (2014). Electricity price forecasting: A review of the state-of-the-art with a look
   into the future. *IJF* 30(4). https://ideas.repec.org/p/wuu/wpaper/hsc1407.html
3. Jędrzejewski, Lago, Marcjasz, Weron (2022). Electricity price forecasting: The dawn of
   machine learning. *IEEE Power & Energy Magazine*. https://arxiv.org/abs/2204.00883
4. Marcjasz, Serafin, Weron (2018). Selection of calibration windows for day-ahead
   electricity price forecasting. *Energies* 11(9). https://www.mdpi.com/1996-1073/11/9/2364
5. Uniejewski, Weron, Ziel (2018). Variance stabilizing transformations for electricity spot
   price forecasting. *IEEE Trans. Power Systems*.
   https://econpapers.repec.org/RePEc:wuu:wpaper:hsc1701 (see also the update for volatile
   periods: https://arxiv.org/abs/2511.13603, not read in detail)
6. Nowotarski, Weron (2015). Computing electricity spot price prediction intervals using
   quantile regression and forecast averaging. *Computational Statistics* 30.
   https://link.springer.com/article/10.1007/s00180-014-0523-0
7. Marcjasz, Narajewski, Weron, Ziel (2023). Distributional neural networks for electricity
   price forecasting. *Energy Economics* 125. https://arxiv.org/abs/2207.02832
8. Lipiecki, Uniejewski, Weron (2024). Postprocessing of point predictions for probabilistic
   forecasting of day-ahead electricity prices: The benefits of using isotonic
   distributional regression. https://arxiv.org/abs/2404.02270 (includes Spain)
9. Michalakopoulos et al. (2025). Data-driven day ahead market prices forecasting: A focus on
   short training set windows. https://arxiv.org/abs/2506.10536
10. Baptiste251001 (2026). French day-ahead electricity price forecasting (repository, not
    peer reviewed). https://github.com/Baptiste251001/fr-day-ahead-price-forecasting
11. Hornek, Sartipi, Tchappi, Fridgen (2025). Benchmarking pre-trained time series models for
    electricity price forecasting. https://arxiv.org/abs/2506.08113
12. Lipiecki, Weron (2026, year unconfirmed). Foundation models for electricity price
    forecasting and battery arbitrage. https://arxiv.org/abs/2609.00089 (includes Spain)
13. Olivares, Challu, Marcjasz, Weron, Dubrawski (2023). Neural basis expansion analysis with
    exogenous variables: Forecasting electricity prices with NBEATSx. *IJF* 39(2).
    https://arxiv.org/abs/2104.05522
14. Kath, Ziel (2018). The value of forecasts: Quantifying the economic gains of accurate
    quarter-hourly electricity price forecasts. https://arxiv.org/abs/1811.08604 (German
    15-min intraday; uses the hourly value in each quarter, no shape model)

I could not read Ziel and Weron (2018) for this review; it remains open if the univariate
versus multivariate question (24 models versus one) comes up.
