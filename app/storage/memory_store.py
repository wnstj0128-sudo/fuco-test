from __future__ import annotations

import json
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from typing import Any

from app.core.models import TradeResult


class MemoryStore:
    def __init__(self, path: str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def record_trade(self, trade: TradeResult) -> None:
        payload = asdict(trade)
        payload["entry_time"] = trade.entry_time.isoformat()
        payload["exit_time"] = trade.exit_time.isoformat()
        with self.path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(payload, ensure_ascii=False) + "\n")

    def load_recent(self, limit: int = 500) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []

        lines = self.path.read_text(encoding="utf-8").splitlines()
        records = []
        for line in lines[-limit:]:
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return records

    def penalty_for_reasons(self, reasons: list[str]) -> float:
        records = self.load_recent()
        failed = [record for record in records if not record.get("success")]
        if len(failed) < 20:
            return 0.0

        factor_counter: Counter[str] = Counter()
        for record in failed:
            factors = record.get("factors", {})
            if factors.get("volume_ratio", 0) < 1.1:
                factor_counter["weak_volume"] += 1
            if factors.get("vwap_gap_pct", 0) < 0:
                factor_counter["below_vwap"] += 1
            if factors.get("rsi_14", 0) > 72:
                factor_counter["rsi_overheated"] += 1

        penalty = 0.0
        if "volume_expansion" not in reasons and factor_counter["weak_volume"] > 10:
            penalty += 8
        if "above_rolling_vwap" not in reasons and factor_counter["below_vwap"] > 10:
            penalty += 8
        return penalty
