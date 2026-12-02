from __future__ import annotations

from dataclasses import dataclass

from app.core.config import Settings
from app.data.binance_client import BinanceClient


@dataclass(frozen=True)
class MarketSymbol:
    symbol: str
    base_asset: str
    quote_asset: str
    quote_volume: float
    trade_count: int


class MarketUniverseAgent:
    def __init__(self, settings: Settings, client: BinanceClient | None = None):
        self.settings = settings
        self.client = client or BinanceClient()

    def select_symbols(self, max_symbols: int | None = None) -> list[MarketSymbol]:
        exchange_info = self.client.get_exchange_info()
        tickers = {
            ticker["symbol"]: ticker
            for ticker in self.client.get_24hr_tickers()
            if "symbol" in ticker
        }

        symbols: list[MarketSymbol] = []
        for item in exchange_info.get("symbols", []):
            if not self._is_allowed_exchange_symbol(item):
                continue

            ticker = tickers.get(item["symbol"])
            if not ticker:
                continue

            quote_volume = float(ticker.get("quoteVolume", 0) or 0)
            trade_count = int(ticker.get("count", 0) or 0)
            if quote_volume < self.settings.universe_min_quote_volume_usdt:
                continue

            symbols.append(
                MarketSymbol(
                    symbol=item["symbol"],
                    base_asset=item["baseAsset"],
                    quote_asset=item["quoteAsset"],
                    quote_volume=quote_volume,
                    trade_count=trade_count,
                )
            )

        symbols.sort(key=lambda value: value.quote_volume, reverse=True)
        limit = max_symbols or self.settings.universe_top_n
        return symbols[:limit]

    def _is_allowed_exchange_symbol(self, item: dict) -> bool:
        if item.get("status") != "TRADING":
            return False
        if item.get("quoteAsset") != self.settings.universe_quote_asset:
            return False
        if item.get("isSpotTradingAllowed") is False:
            return False

        base_asset = item.get("baseAsset", "")
        if len(base_asset) <= 1:
            return False
        if base_asset in set(self.settings.excluded_base_assets):
            return False
        if any(base_asset.endswith(keyword) for keyword in self.settings.excluded_base_keywords):
            return False

        symbol = item.get("symbol", "")
        return symbol.endswith(self.settings.universe_quote_asset)
