; Inno Setup script for KDL HEIC-2-JPG Converter. Built by build_installer.bat.
#define AppName "KDL HEIC-2-JPG Converter"
#define AppVersion "1.1.0"
#define AppExe "KDL HEIC-2-JPG Converter.exe"
#define CtxName "Convert to JPG with KDL"

[Setup]
AppId={{7D3C2B9E-4F1A-4E8B-9C57-0B6A2E1D4F80}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=KDL
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
; per-user install: no administrator rights needed
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=dist
OutputBaseFilename=KDL-HEIC-2-JPG-Converter-Setup-{#AppVersion}
SetupIconFile=app.ico
UninstallDisplayIcon={app}\{#AppExe}
WizardStyle=modern
Compression=lzma2
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked
Name: "contextmenu"; Description: "Add ""{#CtxName}"" to the Explorer right-click menu"

[Files]
Source: "build\installer_app\{#AppName}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
; Explorer right-click menu for .heic/.heif files and for folders (same keys the app's Settings use)
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\KDLHeic2Jpg"; ValueType: string; ValueName: ""; ValueData: "{#CtxName}"; Tasks: contextmenu; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\KDLHeic2Jpg"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\{#AppExe},0"; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\KDLHeic2Jpg"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\KDLHeic2Jpg\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" --convert ""%1"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\KDLHeic2Jpg"; ValueType: string; ValueName: ""; ValueData: "{#CtxName}"; Tasks: contextmenu; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\KDLHeic2Jpg"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\{#AppExe},0"; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\KDLHeic2Jpg"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\KDLHeic2Jpg\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" --convert ""%1"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\Directory\shell\KDLHeic2Jpg"; ValueType: string; ValueName: ""; ValueData: "{#CtxName}"; Tasks: contextmenu; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\Directory\shell\KDLHeic2Jpg"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\{#AppExe},0"; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\Directory\shell\KDLHeic2Jpg\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" --convert ""%1"""; Tasks: contextmenu
; also remove the menu on uninstall when it was switched on later from the app's Settings
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\KDLHeic2Jpg"; Flags: uninsdeletekey dontcreatekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\KDLHeic2Jpg"; Flags: uninsdeletekey dontcreatekey
Root: HKCU; Subkey: "Software\Classes\Directory\shell\KDLHeic2Jpg"; Flags: uninsdeletekey dontcreatekey

[Run]
Filename: "{app}\{#AppExe}"; Description: "Open {#AppName} now"; Flags: nowait postinstall skipifsilent
