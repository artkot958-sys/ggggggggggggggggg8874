; =========================================================================
;  Animate Studio — установщик Windows (Inno Setup 6.x)
;  Сборка:  iscc installer.iss     (или правый клик -> Compile)
;  Перед сборкой выполните:
;     py -m pip install -r requirements.txt
;     py -m PyInstaller --noconfirm AnimateStudio.spec
;  Результат: dist\AnimateStudio\AnimateStudio.exe
; =========================================================================

#define MyAppName "Animate Studio"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "Animate Studio Project"
#define MyAppExeName "AnimateStudio.exe"
#define MyAppSourceDir "dist\AnimateStudio"

[Setup]
AppId={{A7B2C4D6-3E5F-4A8B-9C1D-2E3F4A5B6C7D}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\AnimateStudio
DefaultGroupName={#MyAppName}
UninstallDisplayName={#MyAppName}
UninstallDisplayIcon={app}\{#MyAppExeName}
OutputDir=installer_output
OutputBaseFilename=AnimateStudio-Setup
SetupIconFile=
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ChangesAssociations=yes

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "associate"; Description: "Ассоциировать файлы .animate.json с Animate Studio"; GroupDescription: "Дополнительно:"; Flags: unchecked

[Files]
; Копируем ВСЁ содержимое папки PyInstaller-сборки (exe + _internal с Qt/Pillow/OpenCV)
Source: "{#MyAppSourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\Удалить {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Registry]
Root: HKA; Subkey: "Software\Classes\.animate.json"; ValueType: string; ValueName: ""; ValueData: "AnimateStudioProject"; Flags: uninsdeletevalue; Tasks: associate
Root: HKA; Subkey: "Software\Classes\AnimateStudioProject"; ValueType: string; ValueName: ""; ValueData: "Проект Animate Studio"; Flags: uninsdeletekey; Tasks: associate
Root: HKA; Subkey: "Software\Classes\AnimateStudioProject\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\{#MyAppExeName},0"; Tasks: associate
Root: HKA; Subkey: "Software\Classes\AnimateStudioProject\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#MyAppExeName}"" ""%1"""; Tasks: associate

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Запустить {#MyAppName}"; Flags: nowait postinstall skipifsilent
