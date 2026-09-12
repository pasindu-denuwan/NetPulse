@echo off
title Windows Proxy Switcher - Campus Wi-Fi Mode (192.168.16.2:3128)
color 0B
echo ========================================================
echo   Switching Windows Proxy to CAMPUS / UNIVERSITY Mode
echo ========================================================
echo.
powershell -NoProfile -Command "Set-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings' -Name ProxyEnable -Value 1; Set-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings' -Name ProxyServer -Value '192.168.16.2:3128'; Write-Host '  [SUCCESS] Windows System Proxy is now ENABLED for 192.168.16.2:3128.' -ForegroundColor Cyan; Write-Host '  Campus Wi-Fi Proxy is active!' -ForegroundColor Cyan"
echo.
echo All Windows apps will now route through the university proxy.
echo.
pause
