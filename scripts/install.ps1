param(
    [Parameter(Mandatory = $true)][string]$Archive,
    [string]$InstallDir = "$env:LOCALAPPDATA\iwcli\bin",
    [string]$Checksums = ""
)

$ErrorActionPreference = "Stop"
if (-not $Checksums) {
    $Checksums = Join-Path (Split-Path $Archive -Parent) "SHA256SUMS"
}
$ScriptDir = Split-Path $PSScriptRoot -Parent
python "$ScriptDir\scripts\install_cli.py" `
    --archive $Archive `
    --checksums $Checksums `
    --install-dir $InstallDir
