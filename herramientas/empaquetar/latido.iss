; Instalador de Latido (Inno Setup 6). Lo compila empaquetar.ps1 con /DVersion=x.y.z.
; Se instala por usuario, sin pedir permisos de administrador, en %LOCALAPPDATA%\Programs\Latido.
; Tus datos quedan aparte, en %LOCALAPPDATA%\Latido (ver rutas.py), y al desinstalar se pregunta si borrarlos.

#ifndef Version
  #define Version "0.0.0"
#endif

[Setup]
AppId={{6F1C2B7E-4A0D-4C1B-9E55-1A7C3D2B8F41}
AppName=Latido
AppVersion={#Version}
AppVerName=Latido {#Version}
AppPublisher=Martín Viretti
AppPublisherURL=https://github.com/martinviretti/latido
DefaultDirName={localappdata}\Programs\Latido
DefaultGroupName=Latido
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=salida
OutputBaseFilename=Latido-Setup-{#Version}
SetupIconFile=..\..\icono.ico
UninstallDisplayIcon={app}\Latido.exe
UninstallDisplayName=Latido
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
CloseApplications=force
RestartApplications=no

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
es.Escritorio=Crear un acceso directo en el Escritorio
en.Escritorio=Create a desktop shortcut
es.Inicio=Abrir Latido al iniciar Windows
en.Inicio=Open Latido when Windows starts
es.Abrir=Abrir Latido ahora
en.Abrir=Open Latido now
es.BorrarDatos=¿Borrar también tus datos de Latido (tareas, historial, enfoque y ajustes)?%n%nSi elegís No, quedan en %1 por si lo volvés a instalar.
en.BorrarDatos=Also delete your Latido data (tasks, history, focus and settings)?%n%nIf you choose No, it stays in %1 in case you reinstall.

[Tasks]
Name: "escritorio"; Description: "{cm:Escritorio}"
Name: "inicio"; Description: "{cm:Inicio}"

[Files]
Source: "dist\Latido\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Latido"; Filename: "{app}\Latido.exe"
Name: "{autodesktop}\Latido"; Filename: "{app}\Latido.exe"; Tasks: escritorio
Name: "{userstartup}\Latido"; Filename: "{app}\Latido.exe"; Tasks: inicio

[Run]
Filename: "{app}\Latido.exe"; Description: "{cm:Abrir}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
; cerrar Latido y su motor de voz antes de borrar los archivos
Filename: "{sys}\taskkill.exe"; Parameters: "/F /T /IM Latido.exe"; Flags: runhidden; RunOnceId: "CerrarLatido"

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Datos: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    Datos := ExpandConstant('{localappdata}\Latido');
    if DirExists(Datos) and not UninstallSilent then
      if MsgBox(FmtMessage(CustomMessage('BorrarDatos'), [Datos]), mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
        DelTree(Datos, True, True, True);
  end;
end;
