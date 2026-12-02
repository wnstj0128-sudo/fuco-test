from __future__ import annotations

import json
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from app.agents.behavioral_econ_agent import BehavioralEconAgent
from app.agents.market_universe_agent import MarketSymbol, MarketUniverseAgent
from app.agents.optimization_agent import OptimizationAgent, OptimizationReport, StrategyMetrics
from app.core.config import Settings
from app.core.strategy_params import StrategyParams
from app.data.binance_client import BinanceClient
from app.features.indicators import add_indicators
from app.storage.memory_store import MemoryStore


@dataclass
class MarketScanCandidate:
    symbol: str
    base_asset: str
    quote_volume: float
    trade_count: int
    accepted: bool
    params: StrategyParams | None
    validation: StrategyMetrics | None
    train: StrategyMetrics | None
    objective_score: float


@dataclass
class MarketScanReport:
    scanned_symbols: int
    eligible_symbols: list[str]
    best: MarketScanCandidate | None
    candidates: list[MarketScanCandidate]

    def to_text(self) -> str:
        lines = [
            "Market scan report",
            f"- eligible symbols: {len(self.eligible_symbols)}",
            f"- scanned symbols: {self.scanned_symbols}",
        ]
        if self.best is None:
            lines.append("- selected: none")
            return "\n".join(lines)

        status = "ACCEPTED" if self.best.accepted else "NO_TRADE_GUARD"
        lines.extend(
            [
                f"- selected: {self.best.symbol} ({status})",
                f"- quote volume: {self.best.quote_volume:,.0f} USDT",
                f"- objective score: {self.best.objective_score:.3f}",
            ]
        )
        if self.best.validation is not None:
            valid = self.best.validation
            lines.append(
                f"- validation: trades={valid.trades}, target_hits={valid.wins}, "
                f"win_rate={valid.win_rate:.1f}%, avg={valid.avg_net_return_pct:.3f}%, "
                f"total={valid.total_net_return_pct:.3f}%"
            )

        lines.append("- top candidates:")
        for candidate in self.candidates[:10]:
            marker = "OK" if candidate.accepted else "WAIT"
            valid = candidate.validation
            if valid is None:
                lines.append(f"  {marker} {candidate.symbol}: no validation metrics")
                continue
            lines.append(
                f"  {marker} {candidate.symbol}: hits={valid.wins}/{valid.trades}, "
                f"avg={valid.avg_net_return_pct:.3f}%, total={valid.total_net_return_pct:.3f}%, "
                f"score={candidate.objective_score:.2f}"
            )
        return "\n".join(lines)

    def to_dict(self) -> dict:
        def candidate_to_dict(candidate: MarketScanCandidate) -> dict:
            return {
                "symbol": candidate.symbol,
                "base_asset": candidate.base_asset,
                "quote_volume": candidate.quote_volume,
                "trade_count": candidate.trade_count,
                "accepted": candidate.accepted,
                "params": candidate.params.to_dict() if candidate.params else None,
                "validation": asdict(candidate.validation) if candidate.validation else None,
                "train": asdict(candidate.train) if candidate.train else None,
                "objective_score": candidate.objective_score,
            }

        return {
            "scanned_symbols": self.scanned_symbols,
            "eligible_symbols": self.eligible_symbols,
            "best": candidate_to_dict(self.best) if self.best else None,
            "candidates": [candidate_to_dict(candidate) for candidate in self.candidates],
        }


class MarketScanAgent:
    def __init__(self, settings: Settings, memory: MemoryStore):
        self.settings = settings
        self.memory = memory
        self.client = BinanceClient()
        self.behavioral_econ = BehavioralEconAgent()
        self.universe = MarketUniverseAgent(settings, self.client)

    def scan(self, max_symbols: int, max_combinations: int) -> MarketScanReport:
        universe = self.universe.select_symbols(max_symbols=max_symbols)
        candidates: list[MarketScanCandidate] = []

        for market_symbol in universe:
            candidate = self._scan_symbol(market_symbol, max_combinations)
            if candidate is not None:
                candidates.append(candidate)

        candidates.sort(
            key=lambda candidate: (
                candidate.accepted,
                candidate.objective_score,
                candidate.quote_volume,
            ),
            reverse=True,
        )
        report = MarketScanReport(
            scanned_symbols=len(candidates),
            eligible_symbols=[symbol.symbol for symbol in universe],
            best=candidates[0] if candidates else None,
            candidates=candidates,
        )
        self._save_report(report)
        return report

    def _scan_symbol(
        self,
        market_symbol: MarketSymbol,
        max_combinations: int,
    ) -> MarketScanCandidate | None:
        symbol_settings = replace(self.settings, symbol=market_symbol.symbol)
        try:
            raw = self.client.get_recent_klines(
                market_symbol.symbol,
                symbol_settings.timeframe,
                symbol_settings.lookback_hours * 60,
            )
            if raw.empty:
                return None

            featured = self.behavioral_econ.enrich(add_indicators(raw))
            optimizer = OptimizationAgent(symbol_settings, self.memory)
            optimization = optimizer.optimize(
                featured,
                max_combinations=max_combinations,
                save_report=False,
            )
        except Exception:
            return None

        return self._candidate_from_report(market_symbol, optimization)

    def _candidate_from_report(
        self,
        market_symbol: MarketSymbol,
        report: OptimizationReport,
    ) -> MarketScanCandidate | None:
        if report.best is None:
            return None

        validation = report.best.validation
        accepted = (
            validation.trades >= 3
            and validation.wins > 0
            and validation.avg_net_return_pct > 0
            and validation.total_net_return_pct > 0
        )

        return MarketScanCandidate(
            symbol=market_symbol.symbol,
            base_asset=market_symbol.base_asset,
            quote_volume=market_symbol.quote_volume,
            trade_count=market_symbol.trade_count,
            accepted=accepted,
            params=report.best.params,
            validation=report.best.validation,
            train=report.best.train,
            objective_score=report.best.objective_score,
        )

    def _save_report(self, report: MarketScanReport) -> None:
        Path("reports").mkdir(exist_ok=True)
        Path("reports/latest_market_scan.json").write_text(
            json.dumps(report.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        Path("reports/latest_market_scan.txt").write_text(report.to_text(), encoding="utf-8")
