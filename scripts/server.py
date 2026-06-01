#!/usr/bin/env python3
"""
Token Monitor HTTP Server — Serves a persistent dashboard with real-time
context usage and token consumption via a self-updating donut chart.
"""

import sqlite3
import json
import re
from datetime import datetime, timezone, timedelta
from pathlib import Path
from http.server import HTTPServer, BaseHTTPRequestHandler
from typing import Dict, Any

DB_PATH = Path.home() / ".codex" / "logs_2.sqlite"
LOCAL_TZ = timezone(timedelta(hours=8))
PORT = 9876


def parse_kv(log_body: str) -> Dict[str, str]:
    result: Dict[str, str] = {}
    pattern = re.compile(r'(\S+?)=("(?:[^"\\]|\\.)*"|\S+)')
    for m in pattern.finditer(log_body):
        key = m.group(1)
        val = m.group(2)
        if val.startswith('"') and val.endswith('"'):
            val = val[1:-1]
        some_match = re.match(r'^Some\((.+)\)$', val)
        if some_match:
            val = some_match.group(1)
        result[key] = val
    return result


def get_stats() -> Dict[str, Any]:
    if not DB_PATH.exists():
        return {"error": "Database not found"}

    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row

    # Context
    ctx_rows = conn.execute("""
        SELECT feedback_log_body, ts FROM logs
        WHERE target = 'codex_core::session::turn'
          AND feedback_log_body LIKE '%estimated_token_count=%'
        ORDER BY ts DESC, id DESC LIMIT 1
    """).fetchall()

    context = None
    if ctx_rows:
        log_body = ctx_rows[0]["feedback_log_body"]
        data = parse_kv(log_body)
        model_match = re.search(r'model=(\S+)', log_body)
        est = data.get("estimated_token_count", "0")
        limit = data.get("auto_compact_scope_limit", "1")
        try:
            est_i = int(est) if est.isdigit() else 0
            lim_i = int(limit) if limit.isdigit() else 1
        except (ValueError, TypeError):
            est_i, lim_i = 0, 1
        context = {
            "model": model_match.group(1) if model_match else "?",
            "estimated": est_i,
            "limit": lim_i,
            "pct": round(est_i / lim_i * 100, 2) if lim_i > 0 else 0,
            "limit_reached": data.get("full_context_window_limit_reached") == "true",
        }

    # Today
    now = datetime.now(LOCAL_TZ)
    today_start = int(datetime(now.year, now.month, now.day, tzinfo=LOCAL_TZ).timestamp())
    rows = conn.execute("""
        SELECT feedback_log_body, ts FROM logs
        WHERE target = 'codex_core::session::turn'
          AND feedback_log_body LIKE '%total_usage_tokens=%'
          AND ts >= ?
        ORDER BY ts DESC, id DESC
    """, (today_start,)).fetchall()

    thread_max: Dict[str, Dict] = {}
    for row in rows:
        log_body = row["feedback_log_body"]
        m = re.search(r'thread\.id=([a-f0-9-]+)', log_body)
        if not m:
            continue
        tid = m.group(1)
        if tid in thread_max:
            continue
        data = parse_kv(log_body)
        model_m = re.search(r'model=(\S+)', log_body)
        try:
            tok = int(data.get("total_usage_tokens", "0"))
        except (ValueError, TypeError):
            tok = 0
        thread_max[tid] = {"model": model_m.group(1) if model_m else "?", "tokens": tok}

    total_tokens = sum(t["tokens"] for t in thread_max.values())
    by_model: Dict[str, int] = {}
    for t in thread_max.values():
        by_model[t["model"]] = by_model.get(t["model"], 0) + t["tokens"]

    conn.close()
    return {
        "context": context,
        "today": {
            "total_tokens": total_tokens,
            "thread_count": len(thread_max),
            "by_model": by_model,
        },
        "ts": int(datetime.now(LOCAL_TZ).timestamp()),
    }


def format_num(n: int) -> str:
    if n >= 1_000_000:
        return f"{n/1_000_000:.1f}M"
    elif n >= 1_000:
        return f"{n/1e3:.1f}K"
    return str(n)


HTML = r"""<!DOCTYPE html>
<html lang="zh">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Token Monitor</title>
<style>
  :root { --bg: #1e1e2e; --card: #2a2a3e; --text: #cdd6f4; --sub: #a6adc8; }
  * { margin:0; padding:0; box-sizing:border-box; }
  body {
    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', system-ui, sans-serif;
    background: var(--bg); color: var(--text);
    display: flex; flex-direction: column; align-items: center;
    min-height: 100vh; padding: 24px;
  }
  h1 { font-size: 18px; font-weight: 600; margin-bottom: 20px; color: var(--sub); }
  .dashboard { display: flex; gap: 24px; flex-wrap: wrap; justify-content: center; }
  .card {
    background: var(--card); border-radius: 16px;
    padding: 24px 28px; min-width: 240px;
    display: flex; flex-direction: column; align-items: center;
    box-shadow: 0 4px 24px rgba(0,0,0,.3);
  }
  .card h2 { font-size: 13px; font-weight: 500; color: var(--sub); margin-bottom: 16px;
             text-transform: uppercase; letter-spacing: .5px; }
  .ring-container { position: relative; width: 140px; height: 140px; }
  .ring-svg { transform: rotate(-90deg); }
  .ring-bg { fill: none; stroke: #3a3a52; stroke-width: 10; }
  .ring-fill { fill: none; stroke-width: 10; stroke-linecap: round;
               transition: stroke-dashoffset 1.2s ease, stroke .6s ease; }
  .ring-center { position: absolute; inset: 0; display: flex;
                 flex-direction: column; align-items: center; justify-content: center; }
  .ring-pct { font-size: 28px; font-weight: 700; line-height: 1; }
  .ring-label { font-size: 11px; color: var(--sub); margin-top: 4px; }
  .detail { margin-top: 16px; width: 100%; }
  .detail-row { display: flex; justify-content: space-between; font-size: 12px;
                padding: 4px 0; color: var(--sub); }
  .detail-row span:last-child { color: var(--text); font-weight: 500; }
  .status { font-size: 10px; padding: 2px 8px; border-radius: 99px; margin-top: 8px; }
  .status-ok { background: #22c55e22; color: #22C55E; }
  .status-warn { background: #f59e0b22; color: #F59E0B; }
  .status-danger { background: #ef444422; color: #EF4444; }
  .model-tag { font-size: 10px; color: var(--sub); margin-top: 4px; }
  .refresh { font-size: 10px; color: #585b70; margin-top: 20px; }
  .footer { margin-top: 24px; font-size: 11px; color: #585b70; }
</style>
</head>
<body>
<h1>&#128269; Codex Token Monitor</h1>
<div class="dashboard">
  <div class="card" id="context-card">
    <h2>&#128202; 上下文占用</h2>
    <div class="ring-container">
      <svg class="ring-svg" width="140" height="140" viewBox="0 0 140 140">
        <circle class="ring-bg" cx="70" cy="70" r="58"/>
        <circle class="ring-fill" id="ctx-ring" cx="70" cy="70" r="58"
                stroke-dasharray="364.4" stroke-dashoffset="364.4"/>
      </svg>
      <div class="ring-center">
        <div class="ring-pct" id="ctx-pct">--</div>
        <div class="ring-label">已使用</div>
      </div>
    </div>
    <div class="detail" id="ctx-detail"></div>
    <div class="model-tag" id="ctx-model"></div>
    <div id="ctx-status"></div>
  </div>
  <div class="card" id="token-card">
    <h2>&#128176; 今日 Token</h2>
    <div class="ring-container">
      <svg class="ring-svg" width="140" height="140" viewBox="0 0 140 140">
        <circle class="ring-bg" cx="70" cy="70" r="58"/>
        <circle class="ring-fill" id="tok-ring" cx="70" cy="70" r="58"
                stroke-dasharray="364.4" stroke-dashoffset="364.4"/>
      </svg>
      <div class="ring-center">
        <div class="ring-pct" id="tok-pct">--</div>
        <div class="ring-label">tokens</div>
      </div>
    </div>
    <div class="detail" id="tok-detail"></div>
    <div id="tok-status"></div>
  </div>
</div>
<div class="refresh" id="refresh-msg">&#9203; 加载中...</div>
<div class="footer">自动刷新 &middot; 每 10 秒</div>

<script>
const C = 2 * Math.PI * 58;
function setRing(el, pct) { el.setAttribute('stroke-dashoffset', C - (pct/100)*C); }
function getColor(pct) { return pct>80?'#EF4444':pct>50?'#F59E0B':'#22C55E'; }
function fmt(n) { return n>=1e6?(n/1e6).toFixed(1)+'M':n>=1e3?(n/1e3).toFixed(1)+'K':String(n); }

async function fetchStats() {
  try {
    const r = await fetch('/api/stats');
    const d = await r.json();
    if (d.error) return;
    render(d);
    document.getElementById('refresh-msg').textContent = '✅ 已更新 ' + new Date().toLocaleTimeString('zh-CN');
  } catch(e) {
    document.getElementById('refresh-msg').textContent = '⚠️ 连接失败，重试中...';
  }
}

function render(d) {
  const ctx = d.context;
  if (ctx) {
    const color = getColor(ctx.pct);
    const ring = document.getElementById('ctx-ring');
    ring.setAttribute('stroke', color);
    setRing(ring, Math.min(ctx.pct, 100));
    const pctEl = document.getElementById('ctx-pct');
    pctEl.textContent = ctx.pct.toFixed(1) + '%';
    pctEl.style.color = color;
    document.getElementById('ctx-detail').innerHTML =
      '<div class="detail-row"><span>已用</span><span>'+fmt(ctx.estimated)+'</span></div>'+
      '<div class="detail-row"><span>上限</span><span>'+fmt(ctx.limit)+'</span></div>';
    document.getElementById('ctx-model').textContent = ctx.model;
    const st = document.getElementById('ctx-status');
    if (ctx.limit_reached) st.innerHTML='<span class="status status-danger">🚫 已达上限</span>';
    else if (ctx.pct>80) st.innerHTML='<span class="status status-warn">⚠️ 接近上限</span>';
    else st.innerHTML='<span class="status status-ok">✅ 充裕</span>';
  }
  const today = d.today;
  document.getElementById('tok-pct').textContent = fmt(today.total_tokens);
  document.getElementById('tok-pct').style.color = '#60a5fa';
  const tokPct = Math.min(today.total_tokens/200000*100, 100);
  const tr = document.getElementById('tok-ring');
  tr.setAttribute('stroke', '#60a5fa');
  setRing(tr, Math.max(tokPct, 2));
  let html = '<div class="detail-row"><span>线程数</span><span>'+today.thread_count+'</span></div>';
  for (const [m,t] of Object.entries(today.by_model||{}).sort((a,b)=>b[1]-a[1])) {
    html += '<div class="detail-row"><span>'+(m.length>18?m.slice(0,15)+'...':m)+'</span><span>'+fmt(t)+'</span></div>';
  }
  document.getElementById('tok-detail').innerHTML = html;
  document.getElementById('tok-status').innerHTML = '<span class="status status-ok">📅 今日累计</span>';
}
fetchStats();
setInterval(fetchStats, 10000);
</script>
</body>
</html>"""


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/api/stats":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(json.dumps(get_stats(), ensure_ascii=False).encode())
        elif self.path == "/" or self.path == "/index.html":
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(HTML.encode())
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, format, *args):
        pass


def main():
    print(f"🚀 Token Monitor Dashboard → http://localhost:{PORT}")
    print(f"   Press Ctrl+C to stop.")
    server = HTTPServer(("127.0.0.1", PORT), Handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n👋 Shutting down.")
        server.shutdown()


if __name__ == "__main__":
    main()
