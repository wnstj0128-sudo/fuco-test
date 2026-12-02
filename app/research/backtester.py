from __future__ import annotations

import pandas as pd

from app.core.config import Settings
from app.core.models import BacktestReport, TradeResult
from app.research.factors import extract_trade_factors
from app.research.strategy import ScoringStrategy
from app.storage.memory_store import MemoryStore


class Backtester:
    def __init__(self, settings: Settings, strategy: ScoringStrategy, memory: MemoryStore):
        self.settings = settings
        self.strategy = strategy
        self.memory = memory

    def run(self, data: pd.DataFrame, record_memory: bool = True) -> BacktestReport:
        trades: list[TradeResult] = []
        data = data.dropna().reset_index(drop=True)
        cooldown_until = -1

        for index, row in data.iterrows():
            if index < cooldown_until:
                continue

            signal = self.strategy.score_row(row)
            if not self.strategy.should_enter(signal):
                continue

            exit_index = min(index + self.settings.max_holding_minutes, len(data) - 1)
            future = data.iloc[index + 1 : exit_index + 1]
            if future.empty:
                continue

            trade = self._simulate_trade(row, future, signal.score)
            trades.append(trade)
            if record_memory:
                self.memory.record_trade(trade)
            cooldown_until = exit_index if trade.success else min(index + 15, exit_index)

        return BacktestReport(
            symbol=self.settings.symbol,
            trades=trades,
            target_profit_pct=self.settings.target_profit_pct,
            lookback_hours=self.settings.lookback_hours,
        )

    def _simulate_trade(self, entry: pd.Series, future: pd.DataFrame, signal_score: float) -> TradeResult:
        entry_price = float(entry["close"]) * (1 + self.settings.slippage_pct / 100)
        target_price = entry_price * (1 + self.settings.net_target_pct / 100)
        stop_price = entry_price * (1 - self.settings.stop_loss_pct / 100)

        exit_row = future.iloc[-1]
        reason = "time_exit"

        for _, row in future.iterrows():
            if float(row["low"]) <= stop_price:
                exit_row = row
                reason = "stop_loss"
                break
            if float(row["high"]) >= target_price:
                exit_row = row
                reason = "target_hit"
                break

        raw_exit_price = target_price if reason == "target_hit" else float(exit_row["close"])
        exit_price = raw_exit_price * (1 - self.settings.slippage_pct / 100)
        net_return_pct = ((exit_price - entry_price) / entry_price * 100) - (self.settings.fee_pct * 2)

        factors = extract_trade_factors(entry)

        return TradeResult(
            symbol=self.settings.symbol,
            entry_time=entry["open_time"].to_pydatetime(),
            exit_time=exit_row["open_time"].to_pydatetime(),
            entry_price=entry_price,
            exit_price=exit_price,
            net_return_pct=net_return_pct,
            success=reason == "target_hit",
            reason=reason,
            signal_score=signal_score,
            factors=factors,
        )
