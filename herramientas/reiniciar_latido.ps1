# Cierra Latido (y su proceso de voz) y lo vuelve a abrir con el acceso directo del Escritorio.
Get-CimInstance Win32_Process -Filter "Name='pythonw.exe' OR Name='python.exe'" |
  Where-Object { $_.CommandLine -like '*Latido.pyw*' -or $_.CommandLine -like '*voz.py*--servidor*' } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue; "cerrado $($_.ProcessId)" }
Start-Sleep -Milliseconds 800
Start-Process -FilePath ([Environment]::GetFolderPath('Desktop') + '\Latido.lnk')
"lanzado"
