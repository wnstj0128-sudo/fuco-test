from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from app.core.config import Settings
from app.core.models import Signal, TradeResult
from app.research.factors import extract_trade_factors
from app.storage.memory_store import MemoryStore


@dataclass
class OpenPosition:
    symbol: str
    entry_time: object
    entry_price: float
    target_price: float
    stop_price: float
    signal_score: float
    factors: dict[str, float | str | bool]
    bars_held: int = 0


class PaperTrader:
    def __init__(self, settings: Settings, memory: MemoryStore):
        self.settings = settings
        self.memory = memory
        self.position: OpenPosition | None = None
        self.last_seen_time: object | None = None
        self.balance_krw = settings.initial_paper_balance_krw
        self.realized_pnl_krw = 0.0
        self.closed_trades = 0
        self.winning_trades = 0
        self.event_log: list[str] = []

    def on_bar(self, row: pd.Series, signal: Signal, should_enter: bool) -> str:
        if self.last_seen_time == row["open_time"]:
            return "No new candle."
        self.last_seen_time = row["open_time"]

        if self.position is not None:
            result = self._evaluate_position(row)
            if result is not None:
                self.memory.record_trade(result)
                self._apply_balance(result)
                self.position = None
                message = (
                    f"PAPER EXIT | {result.reason} | net={result.net_return_pct:.3f}% | "
                    f"entry={result.entry_price:.4f} exit={result.exit_price:.4f} | "
                    f"balance={self.balance_krw:,.0f} KRW"
                )
                self._log(message)
                return message
            return (
                f"PAPER HOLD | entry={self.position.entry_price:.4f} "
                f"target={self.position.target_price:.4f} stop={self.position.stop_price:.4f} "
                f"bars={self.position.bars_held}"
            )

        if should_enter:
            self.position = self._open_position(row, signal)
            message = (
                f"PAPER ENTER LONG | entry={self.position.entry_price:.4f} "
                f"target={self.position.target_price:.4f} stop={self.position.stop_price:.4f} | "
                f"balance={self.balance_krw:,.0f} KRW"
            )
            self._log(message)
            return message

        return "PAPER WAIT"

    def snapshot(self) -> dict:
        open_position = None
        if self.position is not None:
            open_position = {
                "symbol": self.position.symbol,
                "entry_time": self.position.entry_time.isoformat(),
                "entry_price": self.position.entry_price,
                "target_price": self.position.target_price,
                "stop_price": self.position.stop_price,
                "signal_score": self.position.signal_score,
                "bars_held": self.position.bars_held,
            }

        win_rate = 0.0
        if self.closed_trades:
            win_rate = self.winning_trades / self.closed_trades * 100

        return {
            "balance_krw": self.balance_krw,
            "initial_balance_krw": self.settings.initial_paper_balance_krw,
            "realized_pnl_krw": self.realized_pnl_krw,
            "realized_return_pct": (
                (self.balance_krw - self.settings.initial_paper_balance_krw)
                / self.settings.initial_paper_balance_krw
                * 100
            ),
            "closed_trades": self.closed_trades,
            "winning_trades": self.winning_trades,
            "win_rate": win_rate,
            "open_position": open_position,
            "events": self.event_log[-30:],
        }

    def _open_position(self, row: pd.Series, signal: Signal) -> OpenPosition:
        entry_price = float(row["close"]) * (1 + self.settings.slippage_pct / 100)
        target_price = entry_price * (1 + self.settings.net_target_pct / 100)
        stop_price = entry_price * (1 - self.settings.stop_loss_pct / 100)
        factors = extract_trade_factors(row)
        return OpenPosition(
            symbol=self.settings.symbol,
            entry_time=row["open_time"].to_pydatetime(),
            entry_price=entry_price,
            target_price=target_price,
            stop_price=stop_price,
            signal_score=signal.score,
            factors=factors,
        )

    def _evaluate_position(self, row: pd.Series) -> TradeResult | None:
        if self.position is None:
            return None

        self.position.bars_held += 1
        reason = None
        raw_exit_price = float(row["close"])

        if float(row["low"]) <= self.position.stop_price:
            reason = "stop_loss"
            raw_exit_price = self.position.stop_price
        elif float(row["high"]) >= self.position.target_price:
            reason = "target_hit"
            raw_exit_price = self.position.target_price
        elif self.position.bars_held >= self.settings.max_holding_minutes:
            reason = "time_exit"

        if reason is None:
            return None

        exit_price = raw_exit_price * (1 - self.settings.slippage_pct / 100)
        net_return_pct = (
            (exit_price - self.position.entry_price) / self.position.entry_price * 100
        ) - (self.settings.fee_pct * 2)

        return TradeResult(
            symbol=self.settings.symbol,
            entry_time=self.position.entry_time,
            exit_time=row["open_time"].to_pydatetime(),
            entry_price=self.position.entry_price,
            exit_price=exit_price,
            net_return_pct=net_return_pct,
            success=reason == "target_hit",
            reason=reason,
            signal_score=self.position.signal_score,
            factors=self.position.factors,
        )

    def _apply_balance(self, result: TradeResult) -> None:
        notional = self.balance_krw * self.settings.paper_trade_fraction
        pnl = notional * (result.net_return_pct / 100)
        self.realized_pnl_krw += pnl
        self.balance_krw += pnl
        self.closed_trades += 1
        if result.success:
            self.winning_trades += 1

    def _log(self, message: str) -> None:
        self.event_log.append(message)
        self.event_log = self.event_log[-100:]
