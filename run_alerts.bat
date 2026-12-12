@echo off
chcp 65001 >nul
cd /d %~dp0
title NEXUS_TRADE Alerts
.venv\Scripts\python.exe -m trade_agent alerts
pause
