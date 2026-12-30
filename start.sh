#!/bin/bash
# Start the page: ./start.sh        Also for the other devices in your home network: HOST=0.0.0.0 ./start.sh
cd "$(dirname "$0")" || exit 1
command -v uv > /dev/null || { echo "This needs uv: https://docs.astral.sh/uv/getting-started/installation/"; exit 1; }
exec uv run --quiet --python 3.12 --no-project --with pyyaml python web/server.py
