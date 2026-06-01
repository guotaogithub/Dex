---
name: token-monitor
description: "Display Codex context window usage and today's token consumption. Reads from local SQLite logs. Supports CLI dashboard, HTTP dashboard with donut rings, and macOS menu bar persistent display."
---

# Token Monitor

Show context usage and daily token consumption for Codex — in terminal, browser, or macOS menu bar.

## Modes

### 1. CLI Dashboard (Quick Check)

```bash
python3 ../../scripts/query_tokens.py
```

### 2. HTTP Dashboard (Persistent Tab)

```bash
python3 ../../scripts/server.py
# Then open http://localhost:9876 in Codex's in-app browser
```

Shows real-time donut rings for context fill % and today's tokens. Auto-refreshes every 10s.

### 3. Menu Bar (Always Visible)

```bash
# One-time setup (auto-start on login):
bash ../../scripts/launch_menu_bar.sh install

# Manual start/stop:
bash ../../scripts/launch_menu_bar.sh start
bash ../../scripts/launch_menu_bar.sh stop
bash ../../scripts/launch_menu_bar.sh status

# Remove from auto-start:
bash ../../scripts/launch_menu_bar.sh uninstall
```

Shows `🟢 6.4% · 96K` in the macOS menu bar. Click for detailed dropdown with per-model breakdown.

- 🟢 Green: <50% context used
- 🟡 Yellow: 50-80% context used
- 🔴 Red: >80% context used

## Data Source

Reads from `~/.codex/logs_2.sqlite` (Codex's local log database). No network calls.

| Metric | Source | Description |
|--------|--------|-------------|
| Context Fill | `codex_core::session::turn` | Estimated token count vs. auto-compact limit |
| Today's Tokens | `codex_core::session::turn` | Cumulative total_usage_tokens per active thread |
| Per-Model Breakdown | Same source | Token usage grouped by model name |

## When to Use

- Before starting a long session to check remaining budget
- When context feels slow — check if the window is nearly full
- Track daily token spend without leaving your workflow
- Menu bar mode: always-visible context health at a glance
