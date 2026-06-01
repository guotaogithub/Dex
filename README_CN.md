# Dex — Codex 增强工具箱

> macOS 菜单栏监控 + DeepSeek API 一键配置

轻量级 macOS 菜单栏应用，以**发光圆环**显示 Codex 上下文窗口占用率。点击展开详细统计：上下文用量、今日 Token、KV 缓存命中率、模型/线程拆分。

🚧 **即将支持**：一键配置 DeepSeek API，重启 Codex 即可原生使用 DeepSeek 模型。

[English Docs](README.md)

## ✨ 特性

- **发光圆环指示器** — 白色弧线按比例填充，一眼看出上下文占用
  - 🟢 <50% · 🟡 50-80% · 🔴 >80%
- **实时更新** — 监听 SQLite 日志文件修改时间，模型响应完成 2 秒内刷新
- **缓存命中率** — KV Cache 命中/未命中统计，了解省钱比例
- **零依赖** — 纯 Objective-C (Cocoa)，系统 clang 编译，无需安装任何包
- **开机自启** — LaunchAgent 管理，登录自动启动

## 📸 截图

> 即将补充 — 截图后放入 `screenshots/` 目录

## 🔧 安装

### 前置条件

- macOS 14+ (Sonoma)
- Codex 桌面客户端
- Python 3（系统自带）
- Command Line Tools：`xcode-select --install`

### 一键安装

```bash
git clone https://github.com/guotaogithub/Dex.git
cd Dex
make install    # 编译 + 安装到 Codex 插件目录
make launchd    # 设置开机自启
```

或手动编译运行：

```bash
make build
make run        # 立即在菜单栏启动
```

## 📊 工作原理

```
Codex 写入日志 → ~/.codex/logs_2.sqlite
                      │
    ┌─────────────────┼──────────────────┐
    │                 │                  │
codex_core::      codex_core::       codex_core::
session::turn     goals              session::turn
    │                 │                  │
estimated_        cached_            total_usage_
token_count       input_tokens       tokens
(上下文填充)       (缓存命中)          (累计消耗)
    │                 │                  │
    └─────────────────┼──────────────────┘
                      │
              TokenMonitorBar
           (每 2 秒检测，变化即更新)
```

## 🏗️ 项目结构

```
Dex/
├── TokenMonitorBar.m        # 菜单栏应用源码 (ObjC)
├── Makefile                 # 编译 & 安装
├── README.md / README_CN.md
├── LICENSE
├── scripts/
│   ├── query_tokens.py      # SQLite → JSON 数据查询
│   ├── server.py            # HTTP 仪表盘（深色 UI + SVG 圆环）
│   └── launch_menu_bar.sh   # 启动/停止/状态管理
├── plugin/                  # Codex 插件
│   ├── .codex-plugin/
│   │   └── plugin.json
│   └── skills/
│       └── token-monitor/
│           └── SKILL.md
└── screenshots/
```

## 🛠️ 技术栈

| 层 | 技术 |
|---|------|
| 菜单栏 UI | Objective-C + Cocoa/AppKit（`NSStatusBarButton` + 自绘 `NSView`） |
| 数据查询 | Python 3（SQLite3 → JSON） |
| Web 仪表盘 | Python `http.server` + 原生 HTML/CSS/JS（SVG 圆环） |
| 进程管理 | `launchd`（LaunchAgent） |
| 编译 | Apple Clang |

## 📄 许可

MIT — 详见 [LICENSE](LICENSE)
