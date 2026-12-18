# Crea (o recrea) los accesos directos de Latido:
#   - en el Escritorio
#   - en la carpeta Inicio de Windows (arranca sola al iniciar sesión)
# Para que NO arranque sola: borrá "Latido.lnk" de la carpeta Inicio
# (Win+R -> shell:startup), o corré este script con -SinInicio.
param([switch]$SinInicio)

$app     = Join-Path $PSScriptRoot "Latido.pyw"
$pythonw = Join-Path $env:USERPROFILE ".venvs\latido\Scripts\pythonw.exe"

function Crear($carpeta) {
    $lnk = Join-Path $carpeta "Latido.lnk"
    $s = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk)
    $s.TargetPath       = $pythonw
    $s.Arguments        = "`"$app`""
    $s.WorkingDirectory = $PSScriptRoot
    $s.IconLocation     = (Join-Path $PSScriptRoot "icono.ico")
    $s.Description      = "Tareas del día como puntitos flotantes"
    $s.Save()
    Write-Output "Acceso directo creado: $lnk"
}

Crear ([Environment]::GetFolderPath('Desktop'))
$inicio = [Environment]::GetFolderPath('Startup')
if ($SinInicio) {
    Remove-Item (Join-Path $inicio "Latido.lnk") -ErrorAction SilentlyContinue
    Write-Output "Quitado del inicio de Windows"
} else {
    Crear $inicio
}
