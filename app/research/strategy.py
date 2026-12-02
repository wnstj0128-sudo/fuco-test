from __future__ import annotations

import pandas as pd

from app.core.config import Settings
from app.core.models import Signal
from app.core.strategy_params import StrategyParams
from app.storage.memory_store import MemoryStore


class ScoringStrategy:
    def __init__(self, settings: Settings, memory: MemoryStore, params: StrategyParams | None = None):
        self.settings = settings
        self.memory = memory
        self.params = params or StrategyParams(min_signal_score=settings.min_signal_score)

    def set_params(self, params: StrategyParams) -> None:
        self.params = params

    def score_row(self, row: pd.Series) -> Signal:
        params = self.params
        score = 0.0
        reasons: list[str] = []
        risk_notes: list[str] = []

        if params.rsi_low <= row.get("rsi_14", 0) <= params.rsi_high:
            score += 15
            reasons.append("rsi_in_momentum_range")
        elif row.get("rsi_14", 0) > params.rsi_overheated:
            risk_notes.append("rsi_overheated")

        if row.get("ema_gap_pct", 0) > 0:
            score += 15
            reasons.append("ema_9_above_21")

        if row.get("macd_hist", 0) > 0:
            score += 15
            reasons.append("positive_macd_hist")

        if row.get("volume_ratio", 0) >= params.volume_ratio_min:
            score += 15
            reasons.append("volume_expansion")

        if row.get("vwap_gap_pct", -999) > 0:
            score += 12
            reasons.append("above_rolling_vwap")

        if row.get("return_15m", 0) > 0 and row.get("return_15m", 0) < params.max_15m_return_pct:
            score += 10
            reasons.append("controlled_15m_momentum")

        atr_pct = row.get("atr_pct", 999)
        if params.atr_min_pct <= atr_pct <= params.atr_max_pct:
            score += 10
            reasons.append("tradable_volatility")
        elif atr_pct > params.atr_risk_pct:
            risk_notes.append("excessive_volatility")

        behavioral_score = 0.0
        if row.get("panic_reversal_score", 0) >= params.panic_reversal_min:
            behavioral_score += 9
            reasons.append("loss_aversion_panic_reversal")

        if row.get("herding_proxy", 0) >= params.herding_min and row.get("fomo_pressure", 0) < params.fomo_risk_threshold:
            behavioral_score += 7
            reasons.append("constructive_herding_with_liquidity")

        if row.get("liquidity_shock_score", 0) >= 0.8 and row.get("vwap_gap_pct", -999) > 0:
            behavioral_score += 6
            reasons.append("liquidity_shock_confirmed")

        if 0.25 <= row.get("trend_efficiency_30m", 0) <= 0.85:
            behavioral_score += 5
            reasons.append("efficient_intraday_trend")

        if row.get("overreaction_risk", 0) > params.overreaction_risk_max:
            risk_notes.append("overreaction_fomo_risk")

        if row.get("panic_pressure", 0) > 2.0 and row.get("close_location", 0) < 0.35:
            risk_notes.append("panic_not_absorbed")

        score += behavioral_score * params.behavioral_weight
        score -= self.memory.penalty_for_reasons(reasons)
        score = max(0.0, min(100.0, score))

        return Signal(
            symbol=self.settings.symbol,
            timestamp=row["open_time"].to_pydatetime(),
            close=float(row["close"]),
            score=score,
            side="long",
            reasons=reasons,
            risk_notes=risk_notes,
        )

    def should_enter(self, signal: Signal) -> bool:
        return signal.score >= self.params.min_signal_score and len(signal.risk_notes) == 0
