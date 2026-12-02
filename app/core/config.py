from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Settings:
    exchange: str = "binance"
    symbol: str = "BTCUSDT"
    timeframe: str = "1m"
    lookback_hours: int = 24
    target_profit_pct: float = 1.5
    max_holding_minutes: int = 120
    fee_pct: float = 0.1
    slippage_pct: float = 0.05
    stop_loss_pct: float = 0.8
    min_signal_score: float = 70.0
    paper_trade_size_usdt: float = 100.0
    initial_paper_balance_krw: float = 1_000_000.0
    paper_trade_fraction: float = 1.0
    memory_path: str = "reports/trade_memory.jsonl"
    universe_quote_asset: str = "USDT"
    universe_top_n: int = 30
    universe_min_quote_volume_usdt: float = 30_000_000.0
    excluded_base_assets: list[str] = field(
        default_factory=lambda: [
            "USDC",
            "FDUSD",
            "TUSD",
            "BUSD",
            "DAI",
            "USDP",
            "USD1",
            "USDE",
            "USDS",
            "EURI",
            "AEUR",
            "EUR",
            "TRY",
            "BRL",
            "DOGE",
            "SHIB",
            "PEPE",
            "FLOKI",
            "BONK",
            "WIF",
            "MEME",
            "TURBO",
            "BABYDOGE",
            "PENGU",
            "U",
            "1000SATS",
            "1000SHIB",
            "1000PEPE",
            "1000CHEEMS",
            "PNUT",
            "MOG",
            "BRETT",
            "TRUMP",
            "MELANIA",
            "PUMP",
            "USELESS",
        ]
    )
    excluded_base_keywords: list[str] = field(
        default_factory=lambda: ["UP", "DOWN", "BULL", "BEAR", "3L", "3S", "5L", "5S"]
    )

    @property
    def total_cost_pct(self) -> float:
        return (self.fee_pct * 2) + (self.slippage_pct * 2)

    @property
    def net_target_pct(self) -> float:
        return self.target_profit_pct + self.total_cost_pct
