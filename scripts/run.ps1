# Start the development server (auto-reload). Host/port come from .env.
# Usage:  powershell -ExecutionPolicy Bypass -File .\scripts\run.ps1
$ErrorActionPreference = "Stop"
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host "ERROR: uv not found. Run .\scripts\setup.ps1 first." -ForegroundColor Red; exit 1
}
if (-not (Test-Path -LiteralPath ".env")) {
    Write-Host "Note: no .env found - using defaults. Run .\scripts\setup.ps1 to create one."
}
uv run python -m app
exit $LASTEXITCODE
