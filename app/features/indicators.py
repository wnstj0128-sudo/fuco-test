from __future__ import annotations

import numpy as np
import pandas as pd


def add_indicators(data: pd.DataFrame) -> pd.DataFrame:
    frame = data.copy()
    frame["return_1m"] = frame["close"].pct_change() * 100
    frame["return_5m"] = frame["close"].pct_change(5) * 100
    frame["return_15m"] = frame["close"].pct_change(15) * 100

    frame["ema_9"] = frame["close"].ewm(span=9, adjust=False).mean()
    frame["ema_21"] = frame["close"].ewm(span=21, adjust=False).mean()
    frame["ema_gap_pct"] = (frame["ema_9"] - frame["ema_21"]) / frame["close"] * 100

    frame["rsi_14"] = rsi(frame["close"], 14)
    frame["macd"], frame["macd_signal"], frame["macd_hist"] = macd(frame["close"])

    frame["volume_ma_20"] = frame["volume"].rolling(20).mean()
    frame["volume_ratio"] = frame["volume"] / frame["volume_ma_20"]
    frame["vwap"] = rolling_vwap(frame, 60)
    frame["vwap_gap_pct"] = (frame["close"] - frame["vwap"]) / frame["vwap"] * 100

    frame["atr_14"] = atr(frame, 14)
    frame["atr_pct"] = frame["atr_14"] / frame["close"] * 100
    frame["high_120m_forward"] = frame["high"].shift(-1).rolling(120).max().shift(-119)
    frame["low_120m_forward"] = frame["low"].shift(-1).rolling(120).min().shift(-119)
    frame["max_forward_return_pct"] = (frame["high_120m_forward"] - frame["close"]) / frame["close"] * 100
    frame["min_forward_return_pct"] = (frame["low_120m_forward"] - frame["close"]) / frame["close"] * 100
    return frame.replace([np.inf, -np.inf], np.nan)


def rsi(series: pd.Series, period: int) -> pd.Series:
    delta = series.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / period, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / period, adjust=False).mean()
    relative_strength = gain / loss
    return 100 - (100 / (1 + relative_strength))


def macd(series: pd.Series) -> tuple[pd.Series, pd.Series, pd.Series]:
    fast = series.ewm(span=12, adjust=False).mean()
    slow = series.ewm(span=26, adjust=False).mean()
    macd_line = fast - slow
    signal = macd_line.ewm(span=9, adjust=False).mean()
    histogram = macd_line - signal
    return macd_line, signal, histogram


def rolling_vwap(frame: pd.DataFrame, window: int) -> pd.Series:
    typical = (frame["high"] + frame["low"] + frame["close"]) / 3
    price_volume = typical * frame["volume"]
    return price_volume.rolling(window).sum() / frame["volume"].rolling(window).sum()


def atr(frame: pd.DataFrame, period: int) -> pd.Series:
    previous_close = frame["close"].shift(1)
    ranges = pd.concat(
        [
            frame["high"] - frame["low"],
            (frame["high"] - previous_close).abs(),
            (frame["low"] - previous_close).abs(),
        ],
        axis=1,
    )
    true_range = ranges.max(axis=1)
    return true_range.ewm(alpha=1 / period, adjust=False).mean()
