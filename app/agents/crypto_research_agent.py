from __future__ import annotations

from datetime import datetime, timezone

from app.agents.behavioral_econ_agent import BehavioralEconAgent
from app.agents.market_scan_agent import MarketScanAgent
from app.agents.optimization_agent import OptimizationAgent
from app.core.config import Settings
from app.core.strategy_params import StrategyParams
from app.data.binance_client import BinanceClient
from app.features.indicators import add_indicators
from app.research.backtester import Backtester
from app.research.factors import TRADE_FACTOR_COLUMNS
from app.research.paper_trader import PaperTrader
from app.research.strategy import ScoringStrategy
from app.storage.memory_store import MemoryStore


class CryptoResearchAgent:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.client = BinanceClient()
        self.memory = MemoryStore(settings.memory_path)
        self.behavioral_econ = BehavioralEconAgent()
        self.strategy = ScoringStrategy(settings, self.memory)
        self.backtester = Backtester(settings, self.strategy, self.memory)
        self.paper_trader = PaperTrader(settings, self.memory)
        self.optimizer = OptimizationAgent(settings, self.memory)
        self.latest_optimization = "Optimization has not run yet."
        self.latest_market_scan = "Market scan has not run yet."

    def prepare_market_frame(self, minutes: int):
        raw = self.client.get_recent_klines(self.settings.symbol, self.settings.timeframe, minutes)
        if raw.empty:
            raise RuntimeError("No market data returned from exchange.")
        return self.behavioral_econ.enrich(add_indicators(raw))

    def run_24h_backtest(self, record_memory: bool = True):
        minutes = self.settings.lookback_hours * 60
        featured = self.prepare_market_frame(minutes)
        return self.backtester.run(featured, record_memory=record_memory)

    def optimize_strategy(self, max_combinations: int = 240) -> str:
        minutes = self.settings.lookback_hours * 60
        featured = self.prepare_market_frame(minutes)
        report = self.optimizer.optimize(featured, max_combinations=max_combinations)
        guard_note = ""
        if self._has_validated_edge(report):
            self.strategy.set_params(report.best.params)
        else:
            self.strategy.set_params(
                StrategyParams(name="no_trade_guard", min_signal_score=101.0)
            )
            guard_note = (
                "\n- guard: no validated target-hit edge found; "
                "new live entries are disabled until the next optimization improves"
            )
        self.latest_optimization = report.to_text() + guard_note
        return self.latest_optimization

    def scan_and_select_market(self, max_symbols: int, max_combinations: int) -> str:
        report = MarketScanAgent(self.settings, self.memory).scan(
            max_symbols=max_symbols,
            max_combinations=max_combinations,
        )
        guard_note = ""

        if report.best is not None:
            if self.paper_trader.position is None:
                self.settings.symbol = report.best.symbol

            if report.best.accepted and report.best.params is not None:
                self.strategy.set_params(report.best.params)
            else:
                self.strategy.set_params(
                    StrategyParams(name="no_trade_guard", min_signal_score=101.0)
                )
                guard_note = (
                    "\n- guard: no scanned symbol has a validated target-hit edge; "
                    "new live entries are disabled"
                )
        else:
            self.strategy.set_params(
                StrategyParams(name="no_trade_guard", min_signal_score=101.0)
            )
            guard_note = "\n- guard: no eligible symbol produced a usable scan result"

        self.latest_market_scan = report.to_text() + guard_note
        self.latest_optimization = self.latest_market_scan
        return self.latest_market_scan

    def _has_validated_edge(self, report) -> bool:
        if report.best is None:
            return False
        validation = report.best.validation
        return (
            validation.trades >= 3
            and validation.wins > 0
            and validation.avg_net_return_pct > 0
            and validation.total_net_return_pct > 0
        )

    def run_live_paper_step(self) -> str:
        minutes = max(240, self.settings.max_holding_minutes + 120)
        featured = self.prepare_market_frame(minutes)
        required_columns = [
            "open_time",
            "open",
            "high",
            "low",
            "close",
            *TRADE_FACTOR_COLUMNS,
        ]
        required_columns = [column for column in required_columns if column in featured.columns]
        featured = featured.dropna(subset=required_columns).reset_index(drop=True)
        latest = featured.iloc[-1]
        signal = self.strategy.score_row(latest)
        decision = "ENTER PAPER LONG" if self.strategy.should_enter(signal) else "WAIT"
        reasons = ", ".join(signal.reasons) if signal.reasons else "none"
        risks = ", ".join(signal.risk_notes) if signal.risk_notes else "none"
        paper_status = self.paper_trader.on_bar(latest, signal, self.strategy.should_enter(signal))

        return (
            f"{datetime.now(timezone.utc).isoformat()} | {self.settings.symbol} | "
            f"strategy={self.strategy.params.name} | price={signal.close:.4f} | "
            f"score={signal.score:.1f} | {decision} | "
            f"reasons={reasons} | risks={risks} | {paper_status}"
        )

    def live_snapshot(self) -> dict:
        return self.paper_trader.snapshot()

    def optimization_snapshot(self) -> str:
        return self.latest_optimization

    def market_scan_snapshot(self) -> str:
        return self.latest_market_scan
