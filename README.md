# Dex — Codex Enhancement Toolkit

> macOS menu bar monitor + DeepSeek API integration for Codex

A lightweight macOS menu bar app that shows **context window usage** as a glowing ring. Click to expand detailed stats: context fill, daily tokens, KV cache hit rate, model/thread breakdown.

🚧 **Coming soon**: Configure DeepSeek API in one click — restart Codex and use DeepSeek models natively.

[中文文档](README_CN.md)

## ✨ Features

- **Glowing ring indicator** — white arc fills proportionally to context usage
  - 🟢 <50% · 🟡 50-80% · 🔴 >80%
- **Real-time updates** — monitors SQLite log mtime, refreshes within 2s of model response
- **Cache hit rate** — KV Cache hit/miss statistics
- **Zero dependencies** — pure Objective-C (Cocoa), compiled with system clang
- **Auto-launch** — LaunchAgent for login startup

## 📸 Screenshots

> Coming soon — add screenshots to `screenshots/`

## 🔧 Install

### Prerequisites

- macOS 14+ (Sonoma)
- Codex desktop app
- Python 3 (system built-in)
- Command Line Tools: `xcode-select --install`

### Quick Install

```bash
git clone https://github.com/guotaogithub/Dex.git
cd Dex
make install    # compile + install to Codex plugin directory
make launchd    # auto-start on login
```

Or build & run manually:

```bash
make build
make run        # launch in menu bar now
```

## 📊 How It Works

```
Codex writes logs → ~/.codex/logs_2.sqlite
                         │
    ┌────────────────────┼───────────────────┐
    │                    │                   │
codex_core::         codex_core::        codex_core::
session::turn        goals               session::turn
    │                    │                   │
estimated_           cached_             total_usage_
token_count          input_tokens        tokens
(context fill)       (cache hits)        (cumulative)
    │                    │                   │
    └────────────────────┼───────────────────┘
                         │
                   TokenMonitorBar
            (2s polling, updates on change)
```

## 🏗️ Structure

```
Dex/
├── TokenMonitorBar.m        # Menu bar app source (ObjC)
├── Makefile                 # Build & install
├── README.md / README_CN.md
├── LICENSE
├── scripts/
│   ├── query_tokens.py      # SQLite → JSON data query
│   ├── server.py            # HTTP dashboard (dark UI + SVG rings)
│   └── launch_menu_bar.sh   # Start/stop/status manager
├── plugin/                  # Codex plugin
│   ├── .codex-plugin/
│   │   └── plugin.json
│   └── skills/
│       └── token-monitor/
│           └── SKILL.md
└── screenshots/
```

## 🛠️ Tech Stack

| Layer | Technology |
|-------|-----------|
| Menu bar UI | Objective-C + Cocoa/AppKit (`NSStatusBarButton` + custom `NSView`) |
| Data query | Python 3 (SQLite3 → JSON) |
| Web dashboard | Python `http.server` + vanilla HTML/CSS/JS (SVG rings) |
| Process mgmt | `launchd` (LaunchAgent) |
| Compiler | Apple Clang |

## 📄 License

MIT — see [LICENSE](LICENSE)
