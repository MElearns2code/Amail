#!/bin/bash
PLIST="$HOME/Library/LaunchAgents/com.emailagent.plist"
launchctl unload "$PLIST" 2>/dev/null
rm -f "$PLIST"
echo "✅ Email Agent removed from login items."
