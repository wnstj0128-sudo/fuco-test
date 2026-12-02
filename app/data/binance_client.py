from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd
import requests


class BinanceClient:
    base_url = "https://api.binance.com"

    def get_exchange_info(self) -> dict:
        response = requests.get(f"{self.base_url}/api/v3/exchangeInfo", timeout=20)
        response.raise_for_status()
        return response.json()

    def get_24hr_tickers(self) -> list[dict]:
        response = requests.get(f"{self.base_url}/api/v3/ticker/24hr", timeout=20)
        response.raise_for_status()
        return response.json()

    def get_klines(self, symbol: str, interval: str = "1m", limit: int = 1000) -> pd.DataFrame:
        url = f"{self.base_url}/api/v3/klines"
        params = {"symbol": symbol.upper(), "interval": interval, "limit": min(limit, 1000)}
        response = requests.get(url, params=params, timeout=20)
        response.raise_for_status()
        rows = response.json()
        return self._klines_to_frame(rows)

    def get_recent_klines(self, symbol: str, interval: str, minutes: int) -> pd.DataFrame:
        frames: list[pd.DataFrame] = []
        remaining = minutes
        end_time = None

        while remaining > 0:
            limit = min(remaining, 1000)
            params = {"symbol": symbol.upper(), "interval": interval, "limit": limit}
            if end_time is not None:
                params["endTime"] = end_time

            response = requests.get(f"{self.base_url}/api/v3/klines", params=params, timeout=20)
            response.raise_for_status()
            rows = response.json()
            if not rows:
                break

            frame = self._klines_to_frame(rows)
            frames.append(frame)
            remaining -= len(frame)
            end_time = int(frame["open_time"].min().timestamp() * 1000) - 1

        if not frames:
            return pd.DataFrame()

        data = pd.concat(frames, ignore_index=True)
        data = data.drop_duplicates("open_time").sort_values("open_time").reset_index(drop=True)
        return data

    def _klines_to_frame(self, rows: list[list]) -> pd.DataFrame:
        columns = [
            "open_time",
            "open",
            "high",
            "low",
            "close",
            "volume",
            "close_time",
            "quote_volume",
            "trade_count",
            "taker_buy_base_volume",
            "taker_buy_quote_volume",
            "ignore",
        ]
        frame = pd.DataFrame(rows, columns=columns)
        numeric_columns = [
            "open",
            "high",
            "low",
            "close",
            "volume",
            "quote_volume",
            "taker_buy_base_volume",
            "taker_buy_quote_volume",
        ]
        for column in numeric_columns:
            frame[column] = pd.to_numeric(frame[column], errors="coerce")

        frame["trade_count"] = pd.to_numeric(frame["trade_count"], errors="coerce").fillna(0).astype(int)
        frame["open_time"] = pd.to_datetime(frame["open_time"], unit="ms", utc=True)
        frame["close_time"] = pd.to_datetime(frame["close_time"], unit="ms", utc=True)
        frame["fetched_at"] = datetime.now(timezone.utc)
        return frame.drop(columns=["ignore"])
