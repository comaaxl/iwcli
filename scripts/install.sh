#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ARCHIVE="${1:?usage: install.sh ARCHIVE [INSTALL_DIR] [SHA256SUMS]}"
INSTALL_DIR="${2:-$HOME/.local/bin}"
CHECKSUMS="${3:-$(dirname "$ARCHIVE")/SHA256SUMS}"
exec python3 "$SCRIPT_DIR/install_cli.py" \
  --archive "$ARCHIVE" \
  --checksums "$CHECKSUMS" \
  --install-dir "$INSTALL_DIR"
