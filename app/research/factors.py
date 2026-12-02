from __future__ import annotations

import math
from typing import Any

import pandas as pd


TRADE_FACTOR_COLUMNS = [
    "rsi_14",
    "ema_gap_pct",
    "macd_hist",
    "volume_ratio",
    "vwap_gap_pct",
    "atr_pct",
    "return_1m",
    "return_5m",
    "return_15m",
    "return_30m",
    "return_60m",
    "realized_volatility_30m",
    "realized_volatility_60m",
    "volatility_regime_z",
    "body_pct",
    "range_pct",
    "upper_wick_ratio",
    "lower_wick_ratio",
    "close_location",
    "volume_zscore_60",
    "quote_volume_zscore_60",
    "drawdown_from_60m_high_pct",
    "rebound_from_60m_low_pct",
    "fomo_pressure",
    "panic_pressure",
    "panic_reversal_score",
    "herding_proxy",
    "overreaction_risk",
    "liquidity_shock_score",
    "trend_efficiency_30m",
]


def extract_trade_factors(row: pd.Series) -> dict[str, float | str | bool]:
    factors: dict[str, float | str | bool] = {}
    for column in TRADE_FACTOR_COLUMNS:
        value: Any = row.get(column)
        if value is None:
            continue
        try:
            number = float(value)
        except (TypeError, ValueError):
            continue
        if math.isfinite(number):
            factors[column] = number
    return factors
