@echo off
chcp 65001 >nul
cd /d %~dp0
title Jarvis Alerts
.venv\Scripts\python.exe -m trade_agent alerts
pause
