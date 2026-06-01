# Token Monitor for Codex
# =======================
# make build     - compile the menu bar app
# make install   - install to ~/.codex/plugins/token-monitor/
# make run       - build & launch the menu bar app
# make clean     - remove build artifacts

APP_NAME  = TokenMonitorBar
SRC       = TokenMonitorBar.m
INSTALL   = $(HOME)/.codex/plugins/token-monitor
LAUNCHD   = $(HOME)/Library/LaunchAgents/com.codex.token-monitor.plist

.PHONY: all build install run clean

all: build

build:
	clang -framework Cocoa -framework Foundation -fobjc-arc -O2 -o $(APP_NAME) $(SRC)
	@echo "✅ Build: $(APP_NAME)"

install: build
	@mkdir -p $(INSTALL)/scripts $(INSTALL)/.codex-plugin $(INSTALL)/skills/token-monitor
	cp $(APP_NAME) $(INSTALL)/scripts/
	cp scripts/query_tokens.py $(INSTALL)/scripts/
	cp scripts/server.py $(INSTALL)/scripts/
	cp scripts/launch_menu_bar.sh $(INSTALL)/scripts/
	cp plugin/.codex-plugin/plugin.json $(INSTALL)/.codex-plugin/
	cp plugin/skills/token-monitor/SKILL.md $(INSTALL)/skills/token-monitor/
	@echo "✅ Installed to $(INSTALL)"
	@echo ""
	@echo "  To auto-start on login, run:  make launchd"

launchd:
	@mkdir -p $(HOME)/Library/LaunchAgents
	@cat > $(LAUNCHD) << 'PLEOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
	<key>Label</key>
	<string>com.codex.token-monitor</string>
	<key>ProgramArguments</key>
	<array>
		<string>$(INSTALL)/scripts/$(APP_NAME)</string>
	</array>
	<key>RunAtLoad</key>
	<true/>
	<key>KeepAlive</key>
	<true/>
	<key>ProcessType</key>
	<string>Interactive</string>
</dict>
</plist>
PLEOF
	launchctl unload $(LAUNCHD) 2>/dev/null || true
	launchctl load $(LAUNCHD) 2>/dev/null || true
	@echo "✅ LaunchAgent installed & started"

uninstall:
	-pkill -f $(APP_NAME) 2>/dev/null
	-launchctl unload $(LAUNCHD) 2>/dev/null
	-rm -f $(LAUNCHD)
	-rm -rf $(INSTALL)
	@echo "🗑️ Uninstalled"

run: build
	-pkill -f $(APP_NAME) 2>/dev/null
	@sleep 0.5
	nohup ./$(APP_NAME) > /dev/null 2>&1 &
	@echo "🚀 Running in menu bar"

clean:
	rm -f $(APP_NAME)
	@echo "🧹 Clean"
