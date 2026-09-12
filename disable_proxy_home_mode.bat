@echo off
title Windows Proxy Switcher - Home Mode (Direct Internet)
color 0A
echo ========================================================
echo   Switching Windows Proxy to HOME / DIRECT INTERNET Mode
echo ========================================================
echo.
powershell -NoProfile -Command "Set-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings' -Name ProxyEnable -Value 0; Write-Host '  [SUCCESS] Windows System Proxy is now DISABLED.' -ForegroundColor Green; Write-Host '  Direct Wi-Fi / Hotspot Internet connection is active!' -ForegroundColor Green"
echo.
echo Antigravity, Browsers, VS Code, and apps will now connect directly to Wi-Fi.
echo.
pause
