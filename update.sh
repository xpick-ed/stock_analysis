#!/usr/bin/env bash
# Refresh all data: download prices + analyst data, rerun backtests, rewrite site/data/*.json
set -euo pipefail
cd "$(dirname "$0")"
uv run python -m pipeline.fetch
uv run python -m pipeline.build
