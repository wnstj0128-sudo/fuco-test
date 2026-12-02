from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from app.agents.crypto_research_agent import CryptoResearchAgent
from app.core.config import Settings
from app.dashboard.server import serve_dashboard


def load_settings(path: str | None) -> Settings:
    if path is None:
        return Settings()

    with open(path, "r", encoding="utf-8") as file:
        raw = json.load(file)
    return Settings(**raw)


def apply_runtime_args(settings: Settings, args: argparse.Namespace) -> Settings:
    if getattr(args, "symbol", None):
        settings.symbol = args.symbol.upper()
    if getattr(args, "max_symbols", None):
        settings.universe_top_n = args.max_symbols
    if getattr(args, "min_quote_volume", None) is not None:
        settings.universe_min_quote_volume_usdt = args.min_quote_volume
    return settings


def run_backtest(args: argparse.Namespace) -> None:
    settings = apply_runtime_args(load_settings(args.config), args)

    agent = CryptoResearchAgent(settings)
    if args.optimize_first:
        if args.scan_market:
            print(
                agent.scan_and_select_market(
                    max_symbols=args.max_symbols,
                    max_combinations=args.max_combinations,
                )
            )
        else:
            print(agent.optimize_strategy(max_combinations=args.max_combinations))
    report = agent.run_24h_backtest()
    print(report.to_text())


def run_live(args: argparse.Namespace) -> None:
    settings = apply_runtime_args(load_settings(args.config), args)

    agent = CryptoResearchAgent(settings)
    if args.scan_market:
        print(
            agent.scan_and_select_market(
                max_symbols=args.max_symbols,
                max_combinations=args.max_combinations,
            )
        )
    print(f"Starting live paper test for {settings.symbol}. Press Ctrl+C to stop.")

    while True:
        try:
            report = agent.run_live_paper_step()
            print(report)
            time.sleep(args.interval_seconds)
        except KeyboardInterrupt:
            print("Stopped live paper test.")
            return


def run_monitor(args: argparse.Namespace) -> None:
    settings = apply_runtime_args(load_settings(args.config), args)

    agent = CryptoResearchAgent(settings)
    if args.scan_market:
        print(
            agent.scan_and_select_market(
                max_symbols=args.max_symbols,
                max_combinations=args.max_combinations,
            )
        )
    else:
        print(agent.optimize_strategy(max_combinations=args.max_combinations))
    print(
        f"Starting monitor for {settings.symbol}. "
        f"Live interval={args.interval_seconds}s, backtest interval={args.backtest_interval_minutes}m."
    )

    last_backtest_at = 0.0
    while True:
        try:
            now = time.time()
            if now - last_backtest_at >= args.backtest_interval_minutes * 60:
                if args.scan_market:
                    print(
                        agent.scan_and_select_market(
                            max_symbols=args.max_symbols,
                            max_combinations=args.max_combinations,
                        )
                    )
                else:
                    print(agent.optimize_strategy(max_combinations=args.max_combinations))
                print(agent.run_24h_backtest().to_text())
                last_backtest_at = now

            print(agent.run_live_paper_step())
            time.sleep(args.interval_seconds)
        except KeyboardInterrupt:
            print("Stopped monitor.")
            return


def run_optimize(args: argparse.Namespace) -> None:
    settings = apply_runtime_args(load_settings(args.config), args)

    agent = CryptoResearchAgent(settings)
    if args.scan_market:
        print(
            agent.scan_and_select_market(
                max_symbols=args.max_symbols,
                max_combinations=args.max_combinations,
            )
        )
    else:
        print(agent.optimize_strategy(max_combinations=args.max_combinations))


def run_dashboard(args: argparse.Namespace) -> None:
    settings = apply_runtime_args(load_settings(args.config), args)

    serve_dashboard(
        settings=settings,
        host=args.host,
        port=args.port,
        interval_seconds=args.interval_seconds,
        backtest_interval_minutes=args.backtest_interval_minutes,
        max_combinations=args.max_combinations,
        scan_market=args.scan_market,
        max_symbols=args.max_symbols,
    )


def run_once(args: argparse.Namespace) -> None:
    settings = apply_runtime_args(load_settings(args.config), args)

    agent = CryptoResearchAgent(settings)
    if args.scan_market:
        print(
            agent.scan_and_select_market(
                max_symbols=args.max_symbols,
                max_combinations=args.max_combinations,
            )
        )
    else:
        print(agent.optimize_strategy(max_combinations=args.max_combinations))
    backtest = agent.run_24h_backtest()
    print(backtest.to_text())
    print(agent.run_live_paper_step())


def add_market_scan_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--scan-market", action="store_true", help="Scan filtered USDT market first")
    parser.add_argument("--max-symbols", type=int, default=30, help="Max filtered symbols to scan")
    parser.add_argument(
        "--min-quote-volume",
        type=float,
        default=None,
        help="Minimum 24h quote volume in USDT for universe filter",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="FucoTest crypto prediction research MVP")
    parser.add_argument("--config", default=None, help="Path to JSON settings file")
    parser.add_argument("--symbol", default=None, help="Trading symbol, e.g. BTCUSDT")

    subparsers = parser.add_subparsers(dest="command", required=True)
    backtest = subparsers.add_parser("backtest", help="Run 24h historical backtest")
    backtest.add_argument("--optimize-first", action="store_true")
    backtest.add_argument("--max-combinations", type=int, default=240)
    backtest.add_argument("--symbol", default=None, help="Trading symbol, e.g. BTCUSDT")
    add_market_scan_args(backtest)

    live = subparsers.add_parser("live", help="Run live paper-test loop")
    live.add_argument("--interval-seconds", type=int, default=60)
    live.add_argument("--max-combinations", type=int, default=80)
    live.add_argument("--symbol", default=None, help="Trading symbol, e.g. BTCUSDT")
    add_market_scan_args(live)

    monitor = subparsers.add_parser("monitor", help="Run rolling 24h backtest and live paper test")
    monitor.add_argument("--interval-seconds", type=int, default=60)
    monitor.add_argument("--backtest-interval-minutes", type=int, default=30)
    monitor.add_argument("--max-combinations", type=int, default=240)
    monitor.add_argument("--symbol", default=None, help="Trading symbol, e.g. BTCUSDT")
    add_market_scan_args(monitor)

    optimize = subparsers.add_parser("optimize", help="Optimize strategy parameters on recent 24h data")
    optimize.add_argument("--max-combinations", type=int, default=240)
    optimize.add_argument("--symbol", default=None, help="Trading symbol, e.g. BTCUSDT")
    add_market_scan_args(optimize)

    dashboard = subparsers.add_parser("dashboard", help="Run browser dashboard with live paper test")
    dashboard.add_argument("--host", default="127.0.0.1")
    dashboard.add_argument("--port", type=int, default=8000)
    dashboard.add_argument("--interval-seconds", type=int, default=60)
    dashboard.add_argument("--backtest-interval-minutes", type=int, default=30)
    dashboard.add_argument("--max-combinations", type=int, default=240)
    dashboard.add_argument("--symbol", default=None, help="Trading symbol, e.g. BTCUSDT")
    add_market_scan_args(dashboard)

    once = subparsers.add_parser("once", help="Run backtest and one live paper-test step")
    once.add_argument("--max-combinations", type=int, default=120)
    once.add_argument("--symbol", default=None, help="Trading symbol, e.g. BTCUSDT")
    add_market_scan_args(once)
    return parser


def main() -> None:
    Path("reports").mkdir(exist_ok=True)
    parser = build_parser()
    args = parser.parse_args()

    if args.command == "backtest":
        run_backtest(args)
    elif args.command == "live":
        run_live(args)
    elif args.command == "monitor":
        run_monitor(args)
    elif args.command == "optimize":
        run_optimize(args)
    elif args.command == "dashboard":
        run_dashboard(args)
    elif args.command == "once":
        run_once(args)


if __name__ == "__main__":
    main()
