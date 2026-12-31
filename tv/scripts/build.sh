#!/bin/bash
# Builds build/antiscroll.apk with the Android SDK's own tools (no Gradle).
#   scripts/build.sh http://<address of the computer that runs start.sh>:8736
set -euo pipefail
cd "$(dirname "$0")/.."
SERVER="${1:-}"
[[ "$SERVER" =~ ^https?://[A-Za-z0-9.-]+(:[0-9]+)?/?$ ]] || { echo "Usage: scripts/build.sh http://<address>:8736"; exit 1; }
[[ "$SERVER" =~ //(localhost|127\.) ]] && { echo "On the TV, $SERVER is the TV itself. Give the address of your computer."; exit 1; }
. scripts/sdk.sh
STUDIO="/Applications/Android Studio.app/Contents/jbr/Contents/Home"
if [ -z "${JAVA_HOME:-}" ] && [ -d "$STUDIO" ]; then export JAVA_HOME="$STUDIO"; fi
[ -z "${JAVA_HOME:-}" ] || export PATH="$JAVA_HOME/bin:$PATH"
javac -version > /dev/null 2>&1 || { echo "No Java compiler. Install a JDK (17 or newer), or set JAVA_HOME."; exit 1; }
newest() { ls -d "$1"* 2>/dev/null | sort -V | tail -1 || true; }
BT="$(newest "$SDK/build-tools/3")"; JAR="$(newest "$SDK/platforms/android-3")/android.jar"
[ -x "$BT/aapt2" ] && [ -f "$JAR" ] || { echo "The SDK needs platforms and build-tools: sdkmanager 'platforms;android-36' 'build-tools;36.1.0' 'platform-tools'"; exit 1; }
command -v zip > /dev/null || { echo "This needs zip."; exit 1; }
mkdir -p build/classes build/assets signing
rm -f build/res.zip build/raw.apk build/aligned.apk build/classes.dex; find build -name '*.class' -delete
printf '%s\n' "$SERVER" > build/assets/server.txt
"$BT/aapt2" compile --dir android/res -o build/res.zip
"$BT/aapt2" link -o build/raw.apk -I "$JAR" --manifest android/AndroidManifest.xml -A android/assets -A build/assets build/res.zip
javac -nowarn --release 11 -cp "$JAR" -d build/classes android/src/io/github/annexiao/antiscroll/*.java
"$BT/d8" --min-api 30 --lib "$JAR" --output build $(find build/classes -name '*.class')
(cd build && zip -q raw.apk classes.dex)
"$BT/zipalign" -f 4 build/raw.apk build/aligned.apk
# Updates must be signed with the same key. Losing it means uninstalling first, which forgets the watching positions.
[ -f signing/key.jks ] || keytool -genkeypair -keystore signing/key.jks -storepass antiscroll -keypass antiscroll -alias antiscroll -keyalg RSA -keysize 2048 -validity 20000 -dname "CN=antiscroll"
"$BT/apksigner" sign --ks signing/key.jks --ks-pass pass:antiscroll --out build/antiscroll.apk build/aligned.apk
echo "Built build/antiscroll.apk for $SERVER"
