from __future__ import annotations

import json
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlparse

from app.agents.crypto_research_agent import CryptoResearchAgent
from app.core.config import Settings


class DashboardState:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.lock = threading.Lock()
        self.latest_live_line = "Waiting for first market tick..."
        self.latest_backtest = "Backtest has not run yet."
        self.latest_optimization = "Optimization has not run yet."
        self.latest_market_scan = "Market scan has not run yet."
        self.last_error = ""
        self.updated_at = ""
        self.balance_history: list[dict[str, float | str]] = [
            {
                "time": datetime.now(timezone.utc).isoformat(),
                "balance": settings.initial_paper_balance_krw,
            }
        ]
        self.paper: dict[str, Any] = {
            "balance_krw": settings.initial_paper_balance_krw,
            "initial_balance_krw": settings.initial_paper_balance_krw,
            "realized_pnl_krw": 0.0,
            "realized_return_pct": 0.0,
            "closed_trades": 0,
            "winning_trades": 0,
            "win_rate": 0.0,
            "open_position": None,
            "events": [],
        }

    def update_live(self, line: str, paper: dict[str, Any]) -> None:
        with self.lock:
            self.latest_live_line = line
            self.paper = paper
            self.updated_at = datetime.now(timezone.utc).isoformat()
            self.balance_history.append(
                {"time": self.updated_at, "balance": float(paper["balance_krw"])}
            )
            self.balance_history = self.balance_history[-300:]
            self.last_error = ""

    def update_backtest(self, text: str) -> None:
        with self.lock:
            self.latest_backtest = text

    def update_optimization(self, text: str) -> None:
        with self.lock:
            self.latest_optimization = text

    def update_market_scan(self, text: str) -> None:
        with self.lock:
            self.latest_market_scan = text

    def update_error(self, error: Exception) -> None:
        with self.lock:
            self.last_error = f"{type(error).__name__}: {error}"
            self.updated_at = datetime.now(timezone.utc).isoformat()

    def snapshot(self) -> dict[str, Any]:
        with self.lock:
            return {
                "symbol": self.settings.symbol,
                "target_profit_pct": self.settings.target_profit_pct,
                "max_holding_minutes": self.settings.max_holding_minutes,
                "latest_live_line": self.latest_live_line,
                "latest_backtest": self.latest_backtest,
                "latest_optimization": self.latest_optimization,
                "latest_market_scan": self.latest_market_scan,
                "last_error": self.last_error,
                "updated_at": self.updated_at,
                "paper": self.paper,
                "balance_history": self.balance_history,
            }


def run_monitor_worker(
    agent: CryptoResearchAgent,
    state: DashboardState,
    interval_seconds: int,
    backtest_interval_minutes: int,
    max_combinations: int,
    scan_market: bool,
    max_symbols: int,
) -> None:
    last_backtest_at = 0.0
    while True:
        try:
            now = time.time()
            if now - last_backtest_at >= backtest_interval_minutes * 60:
                if scan_market:
                    scan_text = agent.scan_and_select_market(
                        max_symbols=max_symbols,
                        max_combinations=max_combinations,
                    )
                    state.update_market_scan(scan_text)
                    state.update_optimization(scan_text)
                else:
                    state.update_optimization(agent.optimize_strategy(max_combinations=max_combinations))
                state.update_backtest(agent.run_24h_backtest().to_text())
                last_backtest_at = now

            line = agent.run_live_paper_step()
            state.update_live(line, agent.live_snapshot())
        except Exception as error:
            state.update_error(error)

        time.sleep(interval_seconds)


def make_handler(state: DashboardState):
    class DashboardHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path == "/":
                self._send_html(DASHBOARD_HTML)
                return
            if parsed.path == "/api/state":
                self._send_json(state.snapshot())
                return
            self.send_error(404)

        def log_message(self, format: str, *args: object) -> None:
            return

        def _send_html(self, html: str) -> None:
            encoded = html.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def _send_json(self, payload: dict[str, Any]) -> None:
            encoded = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

    return DashboardHandler


def serve_dashboard(
    settings: Settings,
    host: str,
    port: int,
    interval_seconds: int,
    backtest_interval_minutes: int,
    max_combinations: int,
    scan_market: bool,
    max_symbols: int,
) -> None:
    agent = CryptoResearchAgent(settings)
    state = DashboardState(settings)
    worker = threading.Thread(
        target=run_monitor_worker,
        args=(
            agent,
            state,
            interval_seconds,
            backtest_interval_minutes,
            max_combinations,
            scan_market,
            max_symbols,
        ),
        daemon=True,
    )
    worker.start()

    server = ThreadingHTTPServer((host, port), make_handler(state))
    print(f"Dashboard running at http://{host}:{port}")
    print("Press Ctrl+C to stop.")
    server.serve_forever()


DASHBOARD_HTML = r"""<!doctype html>
<html lang="ko">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>FucoTest Monitor</title>
  <style>
    :root {
      color-scheme: dark;
      --bg: #101113;
      --panel: #181b1f;
      --panel-2: #20252b;
      --text: #f2f4f6;
      --muted: #9da7b3;
      --line: #303741;
      --green: #2bd576;
      --red: #ff5b66;
      --amber: #f3bc45;
      --cyan: #42c7d9;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      background: var(--bg);
      color: var(--text);
      font-family: Arial, "Segoe UI", sans-serif;
      letter-spacing: 0;
    }
    header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 18px 24px;
      border-bottom: 1px solid var(--line);
      background: #141619;
    }
    h1 { margin: 0; font-size: 22px; font-weight: 700; }
    .sub { color: var(--muted); font-size: 13px; margin-top: 4px; }
    main {
      max-width: 1280px;
      margin: 0 auto;
      padding: 20px;
      display: grid;
      grid-template-columns: 1.35fr 0.9fr;
      gap: 16px;
    }
    .metrics {
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 12px;
      grid-column: 1 / -1;
    }
    .panel, .metric {
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 8px;
    }
    .metric { padding: 14px; min-height: 94px; }
    .label { color: var(--muted); font-size: 12px; }
    .value { font-size: 26px; font-weight: 700; margin-top: 10px; white-space: nowrap; }
    .good { color: var(--green); }
    .bad { color: var(--red); }
    .warn { color: var(--amber); }
    .panel { padding: 16px; }
    h2 { font-size: 15px; margin: 0 0 12px 0; }
    canvas {
      width: 100%;
      height: 300px;
      background: var(--panel-2);
      border: 1px solid var(--line);
      border-radius: 6px;
    }
    pre {
      margin: 0;
      white-space: pre-wrap;
      word-break: break-word;
      color: #dce3eb;
      font-size: 13px;
      line-height: 1.5;
    }
    .feed {
      display: grid;
      gap: 8px;
      max-height: 300px;
      overflow: auto;
    }
    .feed div {
      padding: 9px 10px;
      background: var(--panel-2);
      border: 1px solid var(--line);
      border-radius: 6px;
      color: #dce3eb;
      font-size: 12px;
      line-height: 1.45;
    }
    .status {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      padding: 8px 10px;
      border: 1px solid var(--line);
      border-radius: 999px;
      color: var(--muted);
      font-size: 13px;
      background: var(--panel);
    }
    .dot {
      width: 8px;
      height: 8px;
      border-radius: 50%;
      background: var(--green);
    }
    .position {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 10px;
    }
    .kv {
      padding: 10px;
      border: 1px solid var(--line);
      border-radius: 6px;
      background: var(--panel-2);
      min-height: 62px;
    }
    .kv b { display: block; color: var(--muted); font-size: 12px; margin-bottom: 8px; }
    .kv span { font-size: 16px; font-weight: 700; }
    @media (max-width: 900px) {
      main { grid-template-columns: 1fr; padding: 12px; }
      .metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      header { padding: 14px; align-items: flex-start; gap: 12px; flex-direction: column; }
      .value { font-size: 21px; }
    }
  </style>
</head>
<body>
  <header>
    <div>
      <h1>FucoTest Monitor</h1>
      <div class="sub" id="subtitle">Loading...</div>
    </div>
    <div class="status"><span class="dot"></span><span id="updated">connecting</span></div>
  </header>
  <main>
    <section class="metrics">
      <div class="metric"><div class="label">모의잔고</div><div class="value" id="balance">-</div></div>
      <div class="metric"><div class="label">실현손익</div><div class="value" id="pnl">-</div></div>
      <div class="metric"><div class="label">수익률</div><div class="value" id="returnPct">-</div></div>
      <div class="metric"><div class="label">승률</div><div class="value" id="winRate">-</div></div>
    </section>
    <section class="panel">
      <h2>잔고 추이</h2>
      <canvas id="balanceChart" width="900" height="300"></canvas>
    </section>
    <section class="panel">
      <h2>현재 포지션</h2>
      <div class="position" id="position"></div>
    </section>
    <section class="panel">
      <h2>실시간 판정</h2>
      <pre id="liveLine">-</pre>
    </section>
    <section class="panel">
      <h2>최근 이벤트</h2>
      <div class="feed" id="events"></div>
    </section>
    <section class="panel">
      <h2>마켓 스캔</h2>
      <pre id="marketScan">-</pre>
    </section>
    <section class="panel">
      <h2>최적화 에이전트</h2>
      <pre id="optimization">-</pre>
    </section>
    <section class="panel">
      <h2>24시간 백테스트</h2>
      <pre id="backtest">-</pre>
    </section>
    <section class="panel">
      <h2>상태</h2>
      <pre id="error">-</pre>
    </section>
  </main>
  <script>
    const krw = new Intl.NumberFormat("ko-KR", { maximumFractionDigits: 0 });
    const pct = new Intl.NumberFormat("ko-KR", { maximumFractionDigits: 2 });

    function colorize(element, value) {
      element.classList.remove("good", "bad", "warn");
      if (value > 0) element.classList.add("good");
      if (value < 0) element.classList.add("bad");
      if (value === 0) element.classList.add("warn");
    }

    function drawChart(history) {
      const canvas = document.getElementById("balanceChart");
      const ctx = canvas.getContext("2d");
      const w = canvas.width;
      const h = canvas.height;
      ctx.clearRect(0, 0, w, h);
      ctx.fillStyle = "#20252b";
      ctx.fillRect(0, 0, w, h);
      if (!history || history.length < 2) return;

      const values = history.map(point => point.balance);
      const min = Math.min(...values);
      const max = Math.max(...values);
      const pad = Math.max((max - min) * 0.15, 1000);
      const low = min - pad;
      const high = max + pad;
      const scaleY = value => h - 26 - ((value - low) / (high - low)) * (h - 52);
      const scaleX = index => 24 + (index / (history.length - 1)) * (w - 48);

      ctx.strokeStyle = "#303741";
      ctx.lineWidth = 1;
      for (let i = 0; i < 4; i++) {
        const y = 24 + i * ((h - 48) / 3);
        ctx.beginPath();
        ctx.moveTo(16, y);
        ctx.lineTo(w - 16, y);
        ctx.stroke();
      }

      ctx.strokeStyle = "#42c7d9";
      ctx.lineWidth = 3;
      ctx.beginPath();
      history.forEach((point, index) => {
        const x = scaleX(index);
        const y = scaleY(point.balance);
        if (index === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      });
      ctx.stroke();
    }

    function kv(label, value) {
      return `<div class="kv"><b>${label}</b><span>${value}</span></div>`;
    }

    async function refresh() {
      const response = await fetch("/api/state", { cache: "no-store" });
      const state = await response.json();
      const paper = state.paper;

      document.getElementById("subtitle").textContent =
        `${state.symbol} · target +${state.target_profit_pct}% · max ${state.max_holding_minutes}m`;
      document.getElementById("updated").textContent = state.updated_at || "waiting";
      document.getElementById("balance").textContent = `${krw.format(paper.balance_krw)}원`;
      document.getElementById("pnl").textContent = `${krw.format(paper.realized_pnl_krw)}원`;
      document.getElementById("returnPct").textContent = `${pct.format(paper.realized_return_pct)}%`;
      document.getElementById("winRate").textContent =
        `${pct.format(paper.win_rate)}% (${paper.winning_trades}/${paper.closed_trades})`;
      colorize(document.getElementById("pnl"), paper.realized_pnl_krw);
      colorize(document.getElementById("returnPct"), paper.realized_return_pct);

      const pos = paper.open_position;
      document.getElementById("position").innerHTML = pos ? [
        kv("종목", pos.symbol),
        kv("진입가", pos.entry_price.toFixed(4)),
        kv("목표가", pos.target_price.toFixed(4)),
        kv("손절가", pos.stop_price.toFixed(4)),
        kv("점수", pos.signal_score.toFixed(1)),
        kv("보유봉", pos.bars_held)
      ].join("") : kv("상태", "대기 중");

      document.getElementById("liveLine").textContent = state.latest_live_line;
      document.getElementById("marketScan").textContent = state.latest_market_scan;
      document.getElementById("optimization").textContent = state.latest_optimization;
      document.getElementById("backtest").textContent = state.latest_backtest;
      document.getElementById("error").textContent = state.last_error || "정상";
      document.getElementById("events").innerHTML =
        (paper.events || []).slice().reverse().map(event => `<div>${event}</div>`).join("") ||
        "<div>아직 이벤트 없음</div>";
      drawChart(state.balance_history);
    }

    refresh();
    setInterval(refresh, 3000);
  </script>
</body>
</html>
"""
