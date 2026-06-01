#!/bin/bash
# Launch the Token Monitor menu bar app
# Usage: ./launch_menu_bar.sh [start|stop|status]

APP_PATH="$HOME/.codex/plugins/token-monitor/scripts/TokenMonitorBar"
PLIST_NAME="com.codex.token-monitor.plist"
PLIST_PATH="$HOME/Library/LaunchAgents/$PLIST_NAME"

case "${1:-start}" in
  start)
    # Kill existing instance
    pkill -f TokenMonitorBar 2>/dev/null
    sleep 0.5
    # Launch in background
    nohup "$APP_PATH" > /dev/null 2>&1 &
    echo "✅ Token Monitor 菜单栏已启动"
    ;;

  stop)
    pkill -f TokenMonitorBar 2>/dev/null
    echo "🛑 Token Monitor 菜单栏已停止"
    ;;

  status)
    if pgrep -f TokenMonitorBar > /dev/null; then
      echo "✅ Token Monitor 正在运行 (PID: $(pgrep -f TokenMonitorBar))"
    else
      echo "❌ Token Monitor 未运行"
    fi
    ;;

  install)
    # Create LaunchAgent for auto-start on login
    mkdir -p "$HOME/Library/LaunchAgents"
    cat > "$PLIST_PATH" << PLISTEOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.codex.token-monitor</string>
    <key>ProgramArguments</key>
    <array>
        <string>$APP_PATH</string>
    </array>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <true/>
    <key>ProcessType</key>
    <string>Interactive</string>
</dict>
</plist>
PLISTEOF
    launchctl unload "$PLIST_PATH" 2>/dev/null
    launchctl load "$PLIST_PATH" 2>/dev/null
    echo "✅ LaunchAgent 已安装并启动"
    echo "   下次登录时自动启动"
    ;;

  uninstall)
    launchctl unload "$PLIST_PATH" 2>/dev/null
    rm -f "$PLIST_PATH"
    pkill -f TokenMonitorBar 2>/dev/null
    echo "🗑️ LaunchAgent 已卸载"
    ;;

  *)
    echo "Usage: $0 {start|stop|status|install|uninstall}"
    exit 1
    ;;
esac
