#!/usr/bin/env bash
# Run all offline verification checks from the repository root.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

python3 -m unittest discover -s tests -v
python3 scripts/check-server.py --offline
