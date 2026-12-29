#!/bin/bash
# 安装 macOS launchd 定时任务：每天固定时间自动采集一次。
# 用法：./install_daily.sh            # 默认每天 08:30
#       HOUR=9 MINUTE=0 ./install_daily.sh
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
LABEL="com.yuanshuai.myeye"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
HOUR="${HOUR:-8}"
MINUTE="${MINUTE:-30}"
PY="$(command -v python3)"

mkdir -p "$HOME/Library/LaunchAgents" "$DIR/data"

cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>$PY</string>
    <string>$DIR/collect.py</string>
  </array>
  <key>WorkingDirectory</key><string>$DIR</string>
  <key>StartCalendarInterval</key>
  <dict>
    <key>Hour</key><integer>$HOUR</integer>
    <key>Minute</key><integer>$MINUTE</integer>
  </dict>
  <key>StandardOutPath</key><string>$DIR/data/collect.log</string>
  <key>StandardErrorPath</key><string>$DIR/data/collect.log</string>
  <key>RunAtLoad</key><false/>
</dict>
</plist>
EOF

launchctl unload "$PLIST" 2>/dev/null || true
launchctl load "$PLIST"

echo "已安装定时任务：每天 $(printf '%02d:%02d' "$HOUR" "$MINUTE") 自动采集"
echo "  plist: $PLIST"
echo "  日志:  $DIR/data/collect.log"
echo "立即试跑： launchctl start $LABEL"
echo "卸载：     launchctl unload $PLIST && rm $PLIST"
