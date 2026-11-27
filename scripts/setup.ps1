# One-time (and safe to re-run) setup for Windows (PowerShell 5.1 or 7+).
# Usage:  powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1
#         add -Ai to also install the optional Claude SDK
param([switch]$Ai)
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $Root

function Info($msg) { Write-Host ""; Write-Host "==> $msg" -ForegroundColor Cyan }
function Fail($msg) { Write-Host ""; Write-Host "ERROR: $msg" -ForegroundColor Red; exit 1 }
function Check-Exit($what) { if ($LASTEXITCODE -ne 0) { Fail "$what failed (exit code $LASTEXITCODE)" } }

Info "Checking prerequisites"
if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    Fail "git is not installed. Install it with:  winget install --id Git.Git -e   (then open a new terminal)"
}
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Fail ("uv is not installed. Install it with:`n" +
          "  winget install --id astral-sh.uv -e`n" +
          "  or: powershell -ExecutionPolicy ByPass -c `"irm https://astral.sh/uv/install.ps1 | iex`"`n" +
          "Then open a NEW terminal and re-run this script.")
}
Write-Host ("git: " + (git --version))
Write-Host ("uv:  " + (uv --version))

Info "Installing the pinned Python version via uv (skipped if already installed)"
uv python install; Check-Exit "uv python install"

Info "Creating/updating the virtual environment (.venv) from uv.lock"
if ($Ai) { uv sync --extra ai } else { uv sync }
Check-Exit "uv sync"

if (-not (Test-Path -LiteralPath ".env")) {
    Info "Creating .env from .env.example"
    Copy-Item -LiteralPath ".env.example" -Destination ".env"
    $token = (uv run python -c "import secrets; print(secrets.token_urlsafe(24))").Trim()
    Check-Exit "token generation"
    $envPath = Join-Path $Root ".env"
    $content = [System.IO.File]::ReadAllText($envPath)
    $content = $content.Replace("INGEST_TOKEN=`n", "INGEST_TOKEN=$token`n")
    # Write UTF-8 without BOM so python-dotenv reads it correctly.
    [System.IO.File]::WriteAllText($envPath, $content, (New-Object System.Text.UTF8Encoding $false))
    Write-Host "Generated a random INGEST_TOKEN in .env (keep it private)."
} else {
    Info ".env already exists - leaving it unchanged"
}

Info "Running lint and tests"
& (Join-Path $PSScriptRoot "test.ps1")
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Info "Setup complete. Start the app with: .\scripts\run.ps1  ->  http://127.0.0.1:8000"
