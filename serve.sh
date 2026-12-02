#!/usr/bin/env bash
# Serve the site locally at http://localhost:8000
cd "$(dirname "$0")/site" && exec python3 -m http.server "${1:-8000}"
