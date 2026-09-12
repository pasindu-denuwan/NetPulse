# University Wi-Fi Connectivity Manager - PowerShell Launcher
$ErrorActionPreference = "Stop"

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  University Wi-Fi Connectivity Manager" -ForegroundColor White
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host ""

# Bypass environment proxy for local execution
$env:NO_PROXY = "*"
$env:no_proxy = "*"
$env:HTTP_PROXY = ""
$env:HTTPS_PROXY = ""

Write-Host "Starting diagnostic tool..." -ForegroundColor Green
python -m src.app.main $args
