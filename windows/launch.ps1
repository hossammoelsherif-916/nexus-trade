# يشغّل NEXUS في الخلفية (لو مش شغال) ويفتحه في شباك لوحده زي البرنامج.
param([switch]$Phone)
Add-Type -AssemblyName System.Windows.Forms
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$py = Join-Path $root '.venv\Scripts\pythonw.exe'
$url = 'http://127.0.0.1:8501'

function Test-Up {
    try { (Invoke-WebRequest -UseBasicParsing "$url/_stcore/health" -TimeoutSec 3).Content -eq 'ok' } catch { $false }
}

if (-not (Test-Path $py)) {
    [System.Windows.Forms.MessageBox]::Show('NEXUS مش متسطب. شغّل install.bat الأول.') | Out-Null
    exit 1
}

if ($Phone) {
    # نقفل النسخة اللي شغالة على الكمبيوتر بس، ونشغله للشبكة كلها
    & (Join-Path $PSScriptRoot 'stop.ps1')
}

if (-not (Test-Up)) {
    $address = if ($Phone) { '0.0.0.0' } else { '127.0.0.1' }
    Start-Process -FilePath $py -WorkingDirectory $root -WindowStyle Hidden -ArgumentList @(
        '-m', 'streamlit', 'run', (Join-Path $root 'app.py'),
        '--server.headless', 'true', '--server.address', $address, '--server.port', '8501'
    )
    for ($i = 0; $i -lt 90 -and -not (Test-Up); $i++) { Start-Sleep -Seconds 1 }
}

$edge = @(
    "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe",
    "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1

if ($edge) {
    Start-Process $edge "--app=$url --window-size=1280,860"
} else {
    Start-Process $url
}

if ($Phone) {
    $ip = (Get-NetIPAddress -AddressFamily IPv4 | Where-Object {
        $_.PrefixOrigin -in 'Dhcp', 'Manual' -and $_.IPAddress -notlike '169.*' -and $_.IPAddress -ne '127.0.0.1'
    } | Select-Object -First 1).IPAddress
    [System.Windows.Forms.MessageBox]::Show("افتح اللينك ده من الموبايل (نفس شبكة البيت):`n`nhttp://${ip}:8501", 'NEXUS على الموبايل') | Out-Null
}
