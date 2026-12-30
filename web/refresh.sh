#!/bin/bash
# Fetch every creator's list and rebuild web/public/videos.js. server.py runs this as often as
# `refreshes_per_day` in creators.yaml says, and when the page's
# refresh button is pressed; it can also be run by hand. The log is data/refresh.log.
#
#   refresh.sh            refresh, unless the last run was less than 30 minutes ago and creators.yaml is unchanged since
#   refresh.sh --check    print whether a run may start now: `ok`, `running`, or `wait <seconds>`
#   FORCE=1 refresh.sh    ignore the 30 minutes, and a pause after a bot check
#
# Go easy on the sites: once a day a run asks YouTube for one page per 30 videos of every channel, seconds apart;
# the other runs of that day ask for one page per channel. When YouTube
# shows a bot check or says "too many requests", everything stops for 3 days. Do not shorten the waits.
set -u
export PATH="$PATH:/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$HOME/.cargo/bin"
HERE="$(cd "$(dirname "$0")" && pwd)"; ROOT="$(dirname "$HERE")"
STATE="$ROOT/data/refresh-state"; mkdir -p "$STATE"
LOG="$ROOT/data/refresh.log"; GAP=1800; PAUSE=259200
say() { echo "$(date '+%F %T') $*" >> "$LOG"; }
now=$(date +%s)
# A number kept in a file; 0 when there is none or the file was damaged (a power cut can leave it empty).
number() { local n; n=$(cat "$STATE/$1" 2>/dev/null); case "$n" in "" | *[!0-9]*) echo 0 ;; *) echo "$n" ;; esac; }
# How long until a run is allowed: 0 = now. The one place this is decided (server.py asks with --check).
wait_for() {
  local until last w=0
  until=$(number blocked-until); last=$(number last-run)
  [ "$HERE/creators.yaml" -nt "$STATE/last-run" ] && last=0
  [ "$now" -lt "$until" ] && w=$((until - now))
  [ $((last + GAP - now)) -gt "$w" ] && w=$((last + GAP - now))
  echo "$w"
}
# The command is checked too: after a power cut the number can belong to some other program.
running() { [ -f "$STATE/lock/pid" ] && ps -p "$(cat "$STATE/lock/pid")" -o command= 2>/dev/null | grep -q refresh.sh; }
if [ "${1:-}" = "--check" ]; then
  if running; then echo running; exit 0; fi
  w=$(wait_for); if [ "$w" -gt 0 ]; then echo "wait $w"; else echo ok; fi; exit 0
fi
if running; then say "skip: another run is in progress"; exit 0; fi
if [ "${FORCE:-0}" != 1 ]; then
  w=$(wait_for); if [ "$w" -gt 0 ]; then say "skip: a run is allowed in $((w / 60)) minutes"; exit 0; fi
fi
# mkdir either makes the folder or fails: of two runs started at the same moment only one goes on.
unlock() { rm -f "$STATE/lock/pid"; rmdir "$STATE/lock" 2>/dev/null; }
[ -n "$(find "$STATE/lock" -maxdepth 0 -mmin +1 2>/dev/null)" ] && unlock  # left behind by a power cut
mkdir "$STATE/lock" 2>/dev/null || { say "skip: another run is starting"; exit 0; }
echo $$ > "$STATE/lock/pid"; trap unlock EXIT
echo "$now" > "$STATE/last-run"
# Once a day every channel is fetched in full; the runs in between read only its newest page (QUICK in fetch.sh).
# In full again as soon as creators.yaml has changed. 23 hours, so that a run at the same time every day is the full one.
# Noted before the fetch, so an edit during it counts as a change. If it cannot be noted, stay quick: never full every time.
QUICK=1
[ $((now - $(number last-full))) -ge 82800 ] && QUICK=0
cmp -s "$HERE/creators.yaml" "$STATE/full-creators.yaml" || QUICK=0
if [ $QUICK = 0 ]; then
  { cp "$HERE/creators.yaml" "$STATE/full-creators.yaml" && echo "$now" > "$STATE/last-full"; } 2>/dev/null || { QUICK=1; say "PROBLEM: cannot write in $STATE"; }
fi
export QUICK
# The page shows the text of the file `failed` until a run succeeds.
trouble=""; also() { trouble="${trouble:+$trouble }$1"; say "PROBLEM: $1"; }
pause() { echo $((now + PAUSE)) > "$STATE/blocked-until"; }
line() { echo "$1" | tr '\n' ';'; }
names() { echo "$1" | grep -E 'FAILED|REFUSED' | cut -d' ' -f1 | tr '\n' ' ' | sed 's/ $//'; }
export PY="uv run --quiet --python 3.12 --no-project --with pyyaml python" YTDLP="uvx --quiet --python 3.12 yt-dlp@latest"
if ! v=$($YTDLP --version 2>&1); then
  say "yt-dlp: $(line "$v")"; echo "yt-dlp could not be started, see data/refresh.log" > "$STATE/failed"; exit 1
fi
say "start (yt-dlp $v)"

out=$("$HERE/fetch.sh" 2>&1); youtube=$?; say "youtube quick=$QUICK rc=$youtube: $(line "$out")"
case $youtube in
  0) ;;
  2) pause; also "YouTube showed a bot check: waiting 3 days." ;;
  3) echo "$out" | head -1 > "$STATE/failed"; rm -f "$STATE/last-run" "$STATE/last-full"; exit 1 ;;
  *) also "YouTube: could not fetch $(names "$out")." ;;
esac
# Exact publish dates. A miss only makes some dates rougher: only "too many requests" counts as a problem.
if [ $youtube != 2 ]; then
  out=$($PY "$HERE/fetch_dates.py" 2>&1); rc=$?; say "dates rc=$rc: $(line "$out")"
  if [ $rc = 2 ]; then pause; also "YouTube says too many requests: waiting 3 days."; fi
fi
out=$($PY "$HERE/fetch_instagram.py" 2>&1); rc=$?; say "instagram rc=$rc: $(line "$out")"
case $rc in
  0) ;;
  4) also "Instagram: the token is missing or no longer accepted." ;;
  *) also "Instagram: could not fetch $(names "$out")." ;;
esac
soon=$(echo "$out" | grep '^TOKEN: ends' | cut -d' ' -f3-)
[ -n "$soon" ] && also "The Instagram token ends $soon."
if ! out=$($PY "$HERE/build.py" "$ROOT/data/channels" 2>&1); then also "The list could not be written: $(echo "$out" | tail -1 | cut -c1-160)"; fi
say "built: $(line "$out")"
if [ -n "$trouble" ]; then echo "$trouble" > "$STATE/failed"; say "finished with problems"; exit 1; fi
rm -f "$STATE/failed"; say "done"
