#!/bin/bash
# Puts build/antiscroll.apk on the TV and opens it. The TV must allow debugging (see .claude/skills/tv-app/SKILL.md).
#   scripts/install.sh <the TV's address>[:port]      port: 5555 unless given
set -euo pipefail
cd "$(dirname "$0")/.."
[ -n "${1:-}" ] || { echo "Usage: scripts/install.sh <the TV's address>[:port]"; exit 1; }
[ -f build/antiscroll.apk ] || { echo "Run scripts/build.sh first."; exit 1; }
. scripts/sdk.sh
[ -x "$ADB" ] || { echo "The SDK needs platform-tools: sdkmanager 'platform-tools'"; exit 1; }
TV="$1"; [[ "$TV" == *:* ]] || TV="$TV:5555"
"$ADB" connect "$TV"
[ "$("$ADB" -s "$TV" get-state 2>/dev/null)" = device ] || { echo "The TV does not answer. Is debugging on, and did you accept the question on its screen?"; exit 1; }
"$ADB" -s "$TV" install -r build/antiscroll.apk
"$ADB" -s "$TV" shell am start -S -n io.github.annexiao.antiscroll/.Main > /dev/null
printf 'Installed and opened. To remove it: %q -s %s uninstall io.github.annexiao.antiscroll\n' "$ADB" "$TV"
