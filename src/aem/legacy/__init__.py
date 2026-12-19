"""Hourly models (LEAR, LightGBM, MLP, ensemble + 28-day intra-hour profile), retired.

Since 2026-12-17 the project forecasts the 96 quarter-hours of D natively, with models
trained only on the 15-minute market (from 2025-10-01): see ``aem.models.qh``. The hourly
stack is kept here unchanged so its results (``results/legacy/``) stay reproducible, but no
live run or pipeline imports it.
"""
