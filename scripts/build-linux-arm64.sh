#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
exec uv run --extra build python scripts/build_binary.py --target linux-arm64 "$@"
