[Setup]
AppName=Дикий остров
AppVersion=0.1
DefaultDirName={localappdata}\Programs\DikiyOstrov
DefaultGroupName=Дикий остров
PrivilegesRequired=lowest
OutputDir=dist
OutputBaseFilename=DikiyOstrov-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Files]
Source: "build\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Дикий остров"; Filename: "{app}\DikiyOstrov.exe"
Name: "{autodesktop}\Дикий остров"; Filename: "{app}\DikiyOstrov.exe"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Создать ярлык на рабочем столе"; GroupDescription: "Ярлыки:"

[Run]
Filename: "{app}\DikiyOstrov.exe"; Description: "Запустить Дикий остров"; Flags: nowait postinstall skipifsilent
