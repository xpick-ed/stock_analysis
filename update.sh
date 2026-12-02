#!/usr/bin/env bash
# Refresh all data: download prices + analyst data, rerun backtests, rewrite site/data/*.json
set -euo pipefail
cd "$(dirname "$0")"
uv run python -m pipeline.fetch
uv run python -m pipeline.gurus || echo "13F fetch failed; keeping the previous gurus.json"
uv run python -m pipeline.gooaye || echo "Gooaye fetch failed; keeping the previous gooaye.json"
uv run python -m pipeline.build
