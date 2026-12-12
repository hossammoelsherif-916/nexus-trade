@echo off
chcp 65001 >nul
cd /d %~dp0
title تسطيب NEXUS
echo ===============================================
echo   تسطيب NEXUS - مساعد التداول
echo ===============================================
echo.
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (
  where python >nul 2>nul && python -c "import sys" >nul 2>nul && set "PY=python"
)
if not defined PY (
  echo Python مش متسطب. هفتحلك صفحة التحميل.
  echo نزّل Python 3.12 وعلّم على "Add python.exe to PATH" وبعدين شغّل install.bat تاني.
  start https://www.python.org/downloads/windows/
  pause
  exit /b 1
)
if not exist .venv (
  echo [1/3] بعمل بيئة بايثون...
  %PY% -m venv .venv || (echo فشل & pause & exit /b 1)
)
echo [2/3] بسطّب المكتبات (أول مرة ممكن تاخد وقت حسب سرعة النت)...
.venv\Scripts\python.exe -m pip install --upgrade pip >nul
.venv\Scripts\python.exe -m pip install -r requirements.txt || (echo فشل التسطيب. اتأكد من النت وجرب تاني. & pause & exit /b 1)
echo [3/3] بعمل الأيقونات...
.venv\Scripts\python.exe windows\make_icon.py >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0windows\create_shortcuts.ps1"
echo.
echo ✅ خلصنا! افتح NEXUS من أيقونة NEXUS_TRADE على الديسكتوب.
pause
