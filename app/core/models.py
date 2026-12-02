from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass
class Signal:
    symbol: str
    timestamp: datetime
    close: float
    score: float
    side: str
    reasons: list[str]
    risk_notes: list[str]


@dataclass
class TradeResult:
    symbol: str
    entry_time: datetime
    exit_time: datetime
    entry_price: float
    exit_price: float
    net_return_pct: float
    success: bool
    reason: str
    signal_score: float
    factors: dict[str, float | str | bool]


@dataclass
class BacktestReport:
    symbol: str
    trades: list[TradeResult]
    target_profit_pct: float
    lookback_hours: int

    def to_text(self) -> str:
        if not self.trades:
            return f"No trades found for {self.symbol} in the last {self.lookback_hours}h."

        wins = [trade for trade in self.trades if trade.success]
        avg_return = sum(trade.net_return_pct for trade in self.trades) / len(self.trades)
        best = max(trade.net_return_pct for trade in self.trades)
        worst = min(trade.net_return_pct for trade in self.trades)
        win_rate = len(wins) / len(self.trades) * 100

        return (
            f"Backtest report: {self.symbol}\n"
            f"- trades: {len(self.trades)}\n"
            f"- wins: {len(wins)} ({win_rate:.1f}%)\n"
            f"- avg net return: {avg_return:.3f}%\n"
            f"- best/worst: {best:.3f}% / {worst:.3f}%\n"
            f"- target: +{self.target_profit_pct:.2f}% inside 2h\n"
            f"- generated at: {datetime.now(timezone.utc).isoformat()}"
        )
