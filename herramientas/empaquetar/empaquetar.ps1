# Arma Latido para distribuir:
#   1. Latido.exe con PyInstaller (dist\Latido\)
#   2. la prueba de humo del exe sin Python (probar_exe.py)
#   3. el instalador con Inno Setup (salida\Latido-Setup-x.y.z.exe), si está instalado
# Uso, desde esta carpeta:  .\empaquetar.ps1            (todo)
#                           .\empaquetar.ps1 -SinPrueba (saltea el paso 2)
param([switch]$SinPrueba)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$py = "$env:USERPROFILE\.venvs\latido\Scripts\python.exe"
$env:PYTHONIOENCODING = 'utf-8'

$version = & $py -c "import sys; sys.path.insert(0, r'..\..'); import version; print(version.VERSION)"
Write-Host "Latido $version"

Write-Host "`n[1/3] PyInstaller..."
# PyInstaller escribe su progreso en stderr: con cmd no se confunde con un error de PowerShell
cmd /c "`"$py`" -m PyInstaller latido.spec --noconfirm --distpath dist --workpath build > build.log 2>&1"
if ($LASTEXITCODE -ne 0) { Write-Error "PyInstaller falló: mirá build.log"; exit 1 }

if (-not $SinPrueba) {
    Write-Host "`n[2/3] Prueba de humo del exe..."
    & $py probar_exe.py
    if ($LASTEXITCODE -ne 0) { Write-Error "La prueba del exe falló"; exit 1 }
}

Write-Host "`n[3/3] Instalador..."
$iscc = @(
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) {
    Write-Warning "No encontré Inno Setup 6. Instalalo con: winget install JRSoftware.InnoSetup"
    exit 0
}
& $iscc "/DVersion=$version" latido.iss
if ($LASTEXITCODE -ne 0) { Write-Error "Inno Setup falló"; exit 1 }
Get-Item "salida\Latido-Setup-$version.exe" | Select-Object Name, @{n='MB'; e={[math]::Round($_.Length / 1MB)}}
