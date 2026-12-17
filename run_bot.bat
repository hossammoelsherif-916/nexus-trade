@echo off
chcp 65001 >nul
cd /d %~dp0
title NEXUS_TRADE Telegram Bot
.venv\Scripts\python.exe -m pip install -q "python-telegram-bot[job-queue]>=22.0"
.venv\Scripts\python.exe -m trade_agent bot
pause
