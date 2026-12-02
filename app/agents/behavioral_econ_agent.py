from __future__ import annotations

import numpy as np
import pandas as pd


class BehavioralEconAgent:
    """Transforms behavioral finance ideas into measurable candle features."""

    def enrich(self, data: pd.DataFrame) -> pd.DataFrame:
        frame = data.copy()

        frame["return_30m"] = frame["close"].pct_change(30) * 100
        frame["return_60m"] = frame["close"].pct_change(60) * 100
        frame["realized_volatility_30m"] = frame["return_1m"].rolling(30).std()
        frame["realized_volatility_60m"] = frame["return_1m"].rolling(60).std()
        frame["volatility_regime_z"] = zscore(frame["realized_volatility_30m"], 120)

        candle_range = (frame["high"] - frame["low"]).replace(0, np.nan)
        frame["body_pct"] = (frame["close"] - frame["open"]) / frame["open"] * 100
        frame["range_pct"] = candle_range / frame["open"] * 100
        frame["upper_wick_ratio"] = (frame["high"] - frame[["open", "close"]].max(axis=1)) / candle_range
        frame["lower_wick_ratio"] = (frame[["open", "close"]].min(axis=1) - frame["low"]) / candle_range
        frame["close_location"] = (frame["close"] - frame["low"]) / candle_range

        frame["volume_zscore_60"] = zscore(frame["volume"], 60)
        frame["quote_volume_zscore_60"] = zscore(frame["quote_volume"], 60)

        high_60 = frame["high"].rolling(60).max()
        low_60 = frame["low"].rolling(60).min()
        frame["drawdown_from_60m_high_pct"] = (frame["close"] - high_60) / high_60 * 100
        frame["rebound_from_60m_low_pct"] = (frame["close"] - low_60) / low_60 * 100

        frame["fomo_pressure"] = (
            positive(frame["return_15m"]) * 0.35
            + positive(frame["return_30m"]) * 0.25
            + positive(frame["volume_zscore_60"]) * 0.25
            + positive(frame["vwap_gap_pct"]) * 0.15
        )
        frame["panic_pressure"] = (
            positive(-frame["return_15m"]) * 0.35
            + positive(-frame["return_30m"]) * 0.25
            + positive(frame["volume_zscore_60"]) * 0.2
            + positive(frame["lower_wick_ratio"] - 0.45) * 0.2
        )
        frame["panic_reversal_score"] = (
            positive(-frame["drawdown_from_60m_high_pct"]) * 0.25
            + positive(frame["lower_wick_ratio"] - 0.45) * 0.25
            + positive(frame["close_location"] - 0.55) * 0.25
            + positive(frame["vwap_gap_pct"]) * 0.25
        )
        frame["herding_proxy"] = (
            positive(frame["volume_zscore_60"]) * 0.4
            + positive(frame["quote_volume_zscore_60"]) * 0.25
            + positive(frame["return_15m"]) * 0.2
            + positive(frame["return_30m"]) * 0.15
        )
        frame["overreaction_risk"] = (
            positive(frame["return_30m"] - 1.1) * 0.3
            + positive(frame["rsi_14"] - 72) * 0.25
            + positive(frame["upper_wick_ratio"] - 0.42) * 0.2
            + positive(frame["volatility_regime_z"] - 1.0) * 0.25
        )
        frame["liquidity_shock_score"] = (
            positive(frame["volume_zscore_60"]) * 0.5
            + positive(frame["quote_volume_zscore_60"]) * 0.5
        )
        frame["trend_efficiency_30m"] = frame["return_30m"].abs() / (
            frame["return_1m"].abs().rolling(30).sum().replace(0, np.nan)
        )

        return frame.replace([np.inf, -np.inf], np.nan)


def zscore(series: pd.Series, window: int) -> pd.Series:
    mean = series.rolling(window).mean()
    std = series.rolling(window).std().replace(0, np.nan)
    return (series - mean) / std


def positive(series: pd.Series) -> pd.Series:
    return series.clip(lower=0).fillna(0)
