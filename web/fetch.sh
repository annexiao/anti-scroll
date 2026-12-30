#!/usr/bin/env bash
# Fetch each creator's video list into data/channels/: web/fetch.sh [name ...]   (no name = all)
# Slow on purpose: 3 s between the pages of one channel (YouTube gives about 30 videos a page),
# 20 to 29 s between channels, no login, and it stops at the first bot check.
# How many videos of a channel are fetched is decided in creators.py (FETCH): the newest 300 (10 pages), or 1000 for
# a creator with `show: all`, so one huge channel cannot multiply a day's requests. "Most viewed" is the most viewed of those.
# QUICK=1: only the newest 30 (one page) of each channel, put on top of its stored list by merge.py. A channel with no
# list yet is still fetched in full. refresh.sh decides which it is: in full once a day, quick the other times.
# approximate_date: turns "2 years ago" in the listing into a rough timestamp, with no extra request.
# Which creators, and whether long videos or Shorts, comes from web/creators.yaml (read by creators.py).
# A creator whose `watch` is shorts gives Shorts instead of long videos, and only the newest 20, in one request:
# a channel can have thousands. The Shorts listing carries no length and no view count.
set -uo pipefail
cd "$(dirname "$0")/.." && mkdir -p data/channels
# shellcheck disable=SC2086
# Exit 3 = the list of creators could not be used. Nothing was fetched, and the caller must not build.
CHANNELS=$(${PY:-uv run --quiet --python 3.12 --no-project --with pyyaml python} web/creators.py) || { echo "CONFIG: creators.yaml could not be read, nothing fetched"; exit 3; }
[ -n "$CHANNELS" ] || { echo "no YouTube creator is listed"; exit 0; }
PAGE=30; first=1; failed=0; read_rows=0
while read -r name id tab most; do
  read_rows=$((read_rows + 1))
  if [ $# -gt 0 ]; then case " $* " in *" $name "*) ;; *) continue ;; esac; fi
  top=0; if [ "${QUICK:-0}" = 1 ] && [ "$most" -gt $PAGE ] && [ -s "data/channels/$name.json" ]; then top=1; most=$PAGE; fi
  [ $first = 1 ] || sleep $((20 + RANDOM % 10)); first=0
  if ${YTDLP:-yt-dlp} --flat-playlist --playlist-end "$most" --extractor-args youtubetab:approximate_date --sleep-requests 3 --socket-timeout 20 -J "https://www.youtube.com/channel/$id/$tab" > "data/channels/$name.new" 2> "data/channels/$name.err" < /dev/null \
    && { [ $top = 0 ] || ${PY:-python3} web/merge.py "data/channels/$name.json" "data/channels/$name.new" 2>> "data/channels/$name.err" < /dev/null; }; then
    mv "data/channels/$name.new" "data/channels/$name.json"; rm -f "data/channels/$name.err"; echo "$name ok"
  else
    rm -f "data/channels/$name.new"; failed=1; echo "$name FAILED, kept the old list: $(tail -1 "data/channels/$name.err")"
    if grep -qiE "not a bot|HTTP Error 429" "data/channels/$name.err"; then echo "BOT CHECK: stopped, do not retry today"; exit 2; fi
  fi
done <<< "$CHANNELS"
# The loop reads the list through a temporary file; if that could not be made, it ran zero times and would look like success.
[ "$read_rows" -gt 0 ] || { echo "CONFIG: the list of creators was read but could not be walked, nothing fetched"; exit 3; }
exit $failed
