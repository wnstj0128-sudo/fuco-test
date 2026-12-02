from __future__ import annotations

import itertools
import json
from dataclasses import asdict, dataclass
from pathlib import Path

import pandas as pd

from app.core.config import Settings
from app.core.strategy_params import StrategyParams
from app.research.backtester import Backtester
from app.research.strategy import ScoringStrategy
from app.storage.memory_store import MemoryStore


@dataclass
class StrategyMetrics:
    trades: int
    wins: int
    win_rate: float
    avg_net_return_pct: float
    total_net_return_pct: float
    best_return_pct: float
    worst_return_pct: float
    profit_factor: float


@dataclass
class OptimizationCandidate:
    params: StrategyParams
    train: StrategyMetrics
    validation: StrategyMetrics
    objective_score: float


@dataclass
class OptimizationReport:
    symbol: str
    tested_combinations: int
    best: OptimizationCandidate | None
    top_candidates: list[OptimizationCandidate]

    def to_text(self) -> str:
        if self.best is None:
            return f"Optimization report: {self.symbol}\n- no usable candidate found"

        best = self.best
        params = best.params
        valid = best.validation
        train = best.train
        return (
            f"Optimization report: {self.symbol}\n"
            f"- tested combinations: {self.tested_combinations}\n"
            f"- selected params: {params.name}\n"
            f"- validation trades: {valid.trades}, wins: {valid.wins}, win rate: {valid.win_rate:.1f}%\n"
            f"- validation avg/total net: {valid.avg_net_return_pct:.3f}% / {valid.total_net_return_pct:.3f}%\n"
            f"- validation best/worst: {valid.best_return_pct:.3f}% / {valid.worst_return_pct:.3f}%\n"
            f"- train trades: {train.trades}, train win rate: {train.win_rate:.1f}%\n"
            f"- objective score: {best.objective_score:.3f}\n"
            f"- rsi: {params.rsi_low:.0f}-{params.rsi_high:.0f}, "
            f"volume>={params.volume_ratio_min:.2f}, atr={params.atr_min_pct:.2f}-{params.atr_max_pct:.2f}, "
            f"min_score={params.min_signal_score:.0f}, behavior_weight={params.behavioral_weight:.2f}"
        )

    def to_dict(self) -> dict:
        def candidate_to_dict(candidate: OptimizationCandidate) -> dict:
            return {
                "params": candidate.params.to_dict(),
                "train": asdict(candidate.train),
                "validation": asdict(candidate.validation),
                "objective_score": candidate.objective_score,
            }

        return {
            "symbol": self.symbol,
            "tested_combinations": self.tested_combinations,
            "best": candidate_to_dict(self.best) if self.best else None,
            "top_candidates": [candidate_to_dict(candidate) for candidate in self.top_candidates],
        }


class OptimizationAgent:
    def __init__(self, settings: Settings, memory: MemoryStore):
        self.settings = settings
        self.memory = memory

    def optimize(
        self,
        data: pd.DataFrame,
        max_combinations: int = 240,
        save_report: bool = True,
    ) -> OptimizationReport:
        data = data.dropna().reset_index(drop=True)
        if len(data) < 300:
            return OptimizationReport(self.settings.symbol, 0, None, [])

        split_index = int(len(data) * 0.7)
        train_data = data.iloc[:split_index].reset_index(drop=True)
        validation_data = data.iloc[split_index:].reset_index(drop=True)

        candidates: list[OptimizationCandidate] = []
        grid = select_evenly(build_param_grid(), max_combinations)

        for params in grid:
            train_metrics = self._run_metrics(train_data, params)
            validation_metrics = self._run_metrics(validation_data, params)
            objective = self._objective(train_metrics, validation_metrics)
            candidates.append(
                OptimizationCandidate(
                    params=params,
                    train=train_metrics,
                    validation=validation_metrics,
                    objective_score=objective,
                )
            )

        candidates.sort(key=lambda candidate: candidate.objective_score, reverse=True)
        top = candidates[:10]
        best = top[0] if top else None
        report = OptimizationReport(self.settings.symbol, len(grid), best, top)
        if save_report:
            self._save_report(report)
        return report

    def _run_metrics(self, data: pd.DataFrame, params: StrategyParams) -> StrategyMetrics:
        strategy = ScoringStrategy(self.settings, self.memory, params)
        backtester = Backtester(self.settings, strategy, self.memory)
        report = backtester.run(data, record_memory=False)
        trades = report.trades
        if not trades:
            return StrategyMetrics(0, 0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)

        returns = [trade.net_return_pct for trade in trades]
        target_hits = [trade for trade in trades if trade.success]
        positive_returns = [value for value in returns if value > 0]
        losses = [value for value in returns if value <= 0]
        gross_profit = sum(positive_returns)
        gross_loss = abs(sum(losses))
        profit_factor = gross_profit / gross_loss if gross_loss else gross_profit

        return StrategyMetrics(
            trades=len(trades),
            wins=len(target_hits),
            win_rate=len(target_hits) / len(trades) * 100,
            avg_net_return_pct=sum(returns) / len(returns),
            total_net_return_pct=sum(returns),
            best_return_pct=max(returns),
            worst_return_pct=min(returns),
            profit_factor=profit_factor,
        )

    def _objective(self, train: StrategyMetrics, validation: StrategyMetrics) -> float:
        if validation.trades == 0:
            return -500.0

        sample_penalty = max(0, 3 - validation.trades) * 18
        train_support = min(train.trades, 20) * 0.15
        consistency_bonus = min(train.win_rate, validation.win_rate) * 0.08
        downside_penalty = abs(min(0.0, validation.worst_return_pct)) * 8

        score = (
            validation.avg_net_return_pct * 28
            + validation.total_net_return_pct * 5
            + validation.win_rate * 0.35
            + validation.profit_factor * 4
            + min(validation.trades, 20) * 0.45
            + train_support
            + consistency_bonus
            - sample_penalty
            - downside_penalty
        )
        if validation.total_net_return_pct < 0:
            score -= 25
        if train.trades == 0:
            score -= 30
        return score

    def _save_report(self, report: OptimizationReport) -> None:
        Path("reports").mkdir(exist_ok=True)
        Path("reports/latest_optimization.json").write_text(
            json.dumps(report.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        Path("reports/latest_optimization.txt").write_text(report.to_text(), encoding="utf-8")


def build_param_grid() -> list[StrategyParams]:
    ranges = itertools.product(
        [60.0, 68.0, 76.0],
        [(38.0, 62.0), (43.0, 68.0), (48.0, 74.0)],
        [1.05, 1.25, 1.45],
        [(0.04, 0.70), (0.06, 0.90), (0.08, 1.20)],
        [0.8, 1.2, 1.8],
        [0.75, 1.0, 1.25],
        [1.8, 2.2, 2.6],
        [0.45, 0.55, 0.70],
        [0.55, 0.75, 0.95],
    )
    grid = []
    for index, values in enumerate(ranges, start=1):
        (
            min_score,
            rsi_range,
            volume_min,
            atr_range,
            max_15m,
            behavior_weight,
            fomo_risk,
            panic_min,
            overreaction_max,
        ) = values
        grid.append(
            StrategyParams(
                name=f"opt_{index:04d}",
                min_signal_score=min_score,
                rsi_low=rsi_range[0],
                rsi_high=rsi_range[1],
                volume_ratio_min=volume_min,
                atr_min_pct=atr_range[0],
                atr_max_pct=atr_range[1],
                max_15m_return_pct=max_15m,
                behavioral_weight=behavior_weight,
                fomo_risk_threshold=fomo_risk,
                panic_reversal_min=panic_min,
                overreaction_risk_max=overreaction_max,
            )
        )
    return grid


def select_evenly(items: list[StrategyParams], limit: int) -> list[StrategyParams]:
    if len(items) <= limit:
        return items
    if limit <= 1:
        return items[:1]

    step = (len(items) - 1) / (limit - 1)
    indexes = [round(step * index) for index in range(limit)]
    return [items[index] for index in indexes]
