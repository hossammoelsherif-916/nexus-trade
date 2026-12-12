# يعمل أيقونات NEXUS على الديسكتوب وفي قائمة Start.
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$win = Join-Path $root 'windows'
$icon = Join-Path $win 'nexus.ico'
$ps = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
$shell = New-Object -ComObject WScript.Shell
$desktop = [Environment]::GetFolderPath('Desktop')
$startMenu = Join-Path ([Environment]::GetFolderPath('Programs')) 'NEXUS_TRADE'
New-Item -ItemType Directory -Force -Path $startMenu | Out-Null
# نشيل أيقونات الاسم القديم (Jarvis) لو موجودة
Remove-Item -LiteralPath (Join-Path $desktop 'Jarvis.lnk') -ErrorAction SilentlyContinue
Remove-Item -LiteralPath (Join-Path ([Environment]::GetFolderPath('Programs')) 'Jarvis') -Recurse -Force -ErrorAction SilentlyContinue

function New-Link($path, $script, $extra, $desc) {
    # WScript.Shell لا يحفظ اسم ملف عربي، فنحفظ باسم مؤقت ثم نغيّر الاسم
    $tmp = Join-Path (Split-Path $path) ("nexus_tmp_" + [guid]::NewGuid().ToString('N') + '.lnk')
    $l = $shell.CreateShortcut($tmp)
    $l.TargetPath = $ps
    $l.Arguments = "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$script`" $extra"
    $l.WorkingDirectory = $root
    $l.IconLocation = $icon
    $l.Description = $desc
    $l.Save()
    Move-Item -LiteralPath $tmp -Destination $path -Force
}

$launch = Join-Path $win 'launch.ps1'
$stop = Join-Path $win 'stop.ps1'
New-Link (Join-Path $desktop 'NEXUS_TRADE.lnk') $launch '' 'NEXUS_TRADE - مساعد التداول'
New-Link (Join-Path $startMenu 'NEXUS_TRADE.lnk') $launch '' 'NEXUS_TRADE - مساعد التداول'
New-Link (Join-Path $startMenu 'NEXUS_TRADE (موبايل).lnk') $launch '-Phone' 'تشغيل NEXUS للموبايل'
New-Link (Join-Path $startMenu 'إيقاف NEXUS_TRADE.lnk') $stop '' 'قفل NEXUS'
Write-Host 'اتعملت الأيقونات على الديسكتوب وفي قائمة Start.'
