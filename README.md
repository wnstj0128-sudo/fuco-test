# FucoTest

AI-agent style crypto/stock prediction research system.

This first MVP focuses on crypto:

- downloads recent 1m candles from Binance public API
- builds technical indicators
- searches for entries that can reach a target profit inside 2 hours
- runs a rolling 24h backtest
- runs a live paper-test loop against the current market
- records success/failure factors as JSONL memories
- `monitor` mode repeats the 24h backtest while tracking live paper positions
- optimization agent searches strategy parameters on a train/validation split
- behavioral economics agent adds FOMO, panic, herding, overreaction, liquidity, and volatility-regime signals

This is research software, not financial advice. Do not connect real trading keys until the paper-test and backtest statistics are stable across many market regimes.

## Quick Start

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python main.py backtest --symbol BTCUSDT
python main.py backtest --symbol BTCUSDT --optimize-first --max-combinations 120
python main.py optimize --symbol BTCUSDT --max-combinations 120
python main.py optimize --scan-market --max-symbols 30 --max-combinations 80 --min-quote-volume 30000000
python main.py live --symbol BTCUSDT --interval-seconds 60
python main.py monitor --symbol BTCUSDT --interval-seconds 60 --backtest-interval-minutes 30 --max-combinations 120
python main.py dashboard --scan-market --max-symbols 30 --interval-seconds 60 --backtest-interval-minutes 30 --max-combinations 80
```

## Project Layout

```text
app/
  agents/       agent-like orchestration units
  core/         config and shared models
  data/         market data clients
  features/     indicators and feature engineering
  research/     backtesting and pattern analysis
  storage/      JSONL memory store
config/
  settings.example.json
reports/
  generated reports and paper-trade memories
main.py
```

## Current Strategy

The first strategy is intentionally conservative and transparent. It does not claim magical prediction. It scores a setup using:

- momentum recovery
- RSI range
- MACD histogram improvement
- volume expansion
- VWAP reclaim
- volatility-adjusted risk/reward
- recent failure-memory penalties

The target is configured as `1.5%` gross move with fees/slippage included in evaluation.

## Recommended Workflow

Run this first:

```powershell
python main.py once --symbol BTCUSDT --max-combinations 120
```

Then run the continuous monitor:

```powershell
python main.py monitor --symbol BTCUSDT --interval-seconds 60 --backtest-interval-minutes 30 --max-combinations 120
```

Or run the browser dashboard:

```powershell
python main.py dashboard --scan-market --max-symbols 30 --interval-seconds 60 --backtest-interval-minutes 30 --max-combinations 80
```

Open:

```text
http://127.0.0.1:8000
```

The system writes trade outcomes to:

```text
reports/trade_memory.jsonl
```

If the 24h backtest is negative, do not use real orders. Let the system collect failure patterns first, then improve the strategy thresholds/model.

If the optimizer cannot find a validated target-hit edge, it activates `no_trade_guard`. This prevents new paper entries instead of trading a losing configuration.

To scan the broader Binance USDT market while excluding low-liquidity junk alts, meme coins, stable/fiat pairs, and leveraged tokens:

```powershell
python main.py optimize --scan-market --max-symbols 30 --max-combinations 80 --min-quote-volume 30000000
```

Increase `--max-symbols` to scan more filtered coins. Increase `--min-quote-volume` to make the junk-alt filter stricter.

## Next Build Steps

1. Add more exchanges and coins through `ccxt`.
2. Add order book, funding, open interest, long/short ratio.
3. Add LightGBM model training on generated labels.
4. Add a dashboard.
5. Add stock theme/news agents after the crypto loop is measurable.
