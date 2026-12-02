from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class StrategyParams:
    name: str = "base"
    min_signal_score: float = 70.0
    rsi_low: float = 43.0
    rsi_high: float = 68.0
    rsi_overheated: float = 78.0
    volume_ratio_min: float = 1.35
    atr_min_pct: float = 0.08
    atr_max_pct: float = 0.9
    atr_risk_pct: float = 1.2
    max_15m_return_pct: float = 1.2
    behavioral_weight: float = 1.0
    fomo_risk_threshold: float = 2.2
    panic_reversal_min: float = 0.55
    herding_min: float = 0.55
    overreaction_risk_max: float = 0.75

    def to_dict(self) -> dict:
        return asdict(self)
