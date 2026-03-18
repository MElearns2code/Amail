#!/bin/bash
# Adds the Email Agent to macOS Login Items so it starts automatically.
# Run this once: bash add_to_login_items.sh

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PLIST="$HOME/Library/LaunchAgents/com.emailagent.plist"
PYTHON=$(which python3)

cat > "$PLIST" << EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.emailagent</string>
    <key>ProgramArguments</key>
    <array>
        <string>$PYTHON</string>
        <string>$SCRIPT_DIR/menubar_agent.py</string>
    </array>
    <key>RunAtLoad</key>
    <true/>
    <key>WorkingDirectory</key>
    <string>$SCRIPT_DIR</string>
    <key>StandardOutPath</key>
    <string>$SCRIPT_DIR/agent.log</string>
    <key>StandardErrorPath</key>
    <string>$SCRIPT_DIR/agent.log</string>
</dict>
</plist>
EOF

launchctl load "$PLIST"
echo "✅ Email Agent added to login items. It will start automatically on next login."
echo "   To start it now: launchctl start com.emailagent"
echo "   To remove it:    bash remove_from_login_items.sh"
