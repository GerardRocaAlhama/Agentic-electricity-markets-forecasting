---
name: leakage-audit
description: Data leakage and metrics audit of a Data or Modeling PR before approving it. Use it as the Critic on every PR that adds features or models or touches the backtest.
---

# Leakage audit

Golden rule: to forecast delivery day D, only what was published **before 12:00 CET
(11:00 UTC in winter, 10:00 UTC in summer) on D-1** may be used.

## 1. Feature inventory

List every variable that goes into the model (or that the PR adds to `data/processed/`).
For each, fill in:

| Variable | Forecast or actual? | `published_at_utc` or documented time | Before cutoff? | Test that checks it |
|---|---|---|---|---|

Fail if:

- It is an **actual value** for day D (actual demand, actual generation, reanalysis
  weather, the price of D) used as a feature.
- It is a forecast with no publication time and no line in `docs/decisions.md` that
  justifies it.
- There is no test.

## 2. Time cutoff in the code

- Find where dates are filtered: `grep -rn "published_at_utc\|cutoff\|as_of" src/`.
- Check that the cutoff is computed in Madrid time and converted to UTC (DST changes).
- Price lags: the most recent allowed is day D-1 (OMIE publishes it on D-2 around 13:00,
  so it exists at 12:00 on D-1). The price of D **never**.
- `shift`, `rolling`, `resample`: check they do not look ahead (`center=True`,
  `shift(-k)`, `bfill`, interpolation across the cutoff).

## 3. Backtest

- Train and test split by delivery date; nothing from the test period in the fit.
- Scalers, imputation, feature selection and hyperparameters fitted only on each
  window's training data.
- 23/25-hour days (92/100 quarters) present and correctly aligned.
- The naive is evaluated on exactly the same days and periods as the model.

## 4. Metric plausibility

- Compare with the naive: rMAE = MAE_model / MAE_naive.
- In the literature (Lago et al. 2021), LEAR and DNN typically land at rMAE ~0.6–0.8 on
  European markets. An rMAE < 0.4 is suspicious until proven otherwise.
- Look at the error by month and by hour: an improvement concentrated in a few hours or in
  an odd period is usually a bug.

## 5. Smoke test

If you can, run one of these:

- Shift a feature one day forward: if the error **improves**, there is leakage.
- Replace a forecast with noise: if the error barely changes, the feature adds nothing
  (or something else is being used in its place).

## Output

Write in the PR the inventory (table), the failures with file and line, and the verdict.
Whatever you cannot check goes as "not verified".
