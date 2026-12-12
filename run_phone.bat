@echo off
chcp 65001 >nul
cd /d %~dp0
if not exist .venv (
  where py >nul 2>nul && (py -3 -m venv .venv) || (python -m venv .venv)
  .venv\Scripts\python.exe -m pip install -r requirements.txt
)
echo.
echo ===============================================
echo  افتح اللينك ده من الموبايل (لازم يكون على نفس الواي فاي):
for /f "usebackq delims=" %%i in (`powershell -NoProfile -Command "(Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.PrefixOrigin -in 'Dhcp','Manual' -and $_.IPAddress -notlike '169.*' -and $_.IPAddress -ne '127.0.0.1' } | Select-Object -First 1).IPAddress"`) do echo     http://%%i:8501
echo  لو ويندوز سألك عن الـ Firewall اختار Allow (Private networks)
echo ===============================================
echo.
.venv\Scripts\python.exe -m streamlit run app.py --server.address 0.0.0.0
