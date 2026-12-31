# Sourced by the other scripts: finds the Android SDK and Java.
for d in "${ANDROID_HOME:-}" "$HOME/Library/Android/sdk" "$HOME/Android/Sdk"; do [ -n "$d" ] && [ -d "$d" ] && { SDK="$d"; break; }; done
[ -n "${SDK:-}" ] || { echo "No Android SDK. Install Android Studio, or its command-line tools, or set ANDROID_HOME."; exit 1; }
ADB="$SDK/platform-tools/adb"
