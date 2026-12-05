$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
uv run --extra build python scripts/build_binary.py --target windows-x64 @args
