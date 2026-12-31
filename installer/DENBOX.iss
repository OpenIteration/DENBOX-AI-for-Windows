; Installs DENBOX AI for one person, without an administrator. Made by package.ps1 with the Inno Setup of parts.json.
#ifndef App
  #error Run package.ps1
#endif
#define Name "DENBOX AI"

[Setup]
AppId={{3663A177-A98A-438B-A0EC-37FCF7A0610B}
AppName={#Name}
AppVersion={#Version}
AppPublisher=OpenIteration
VersionInfoVersion={#Version}
DefaultDirName={localappdata}\Programs\{#Name}
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64os
ArchitecturesInstallIn64BitMode=x64os
; Windows 10 2004 is the first with GetNetworkConnectivityHint, by which the app knows a connection that costs. .NET Framework 4.8 is there since 1903
MinVersion=10.0.19041
; An update removes the old files first, so Cancel in the middle would leave no app at all. Before that, it can be cancelled
AllowCancelDuringInstall=no
SetupIconFile=..\host\app.ico
UninstallDisplayIcon={app}\{#Name}.exe
UninstallDisplayName={#Name}
SetupMutex=DENBOX AI setup
; The app closes itself, see Closed below
CloseApplications=no
RestartApplications=no
OutputDir={#Out}
OutputBaseFilename=DENBOX-AI-{#Version}-Windows-x64-Setup
; The page before anything is installed: the terms for the Microsoft code inside Python's programs. The same file goes into the folder of the app and the ZIP.
; Without questions (/VERYSILENT) there is no page; the file says that installing it means agreeing.
LicenseFile={#App}\TERMS.txt
WizardStyle=modern
; The same files give the same installer, whenever and wherever it is made
TouchDate=2026-01-01
TouchTime=00:00
TimeStampsInUTC=yes
#ifdef Quick
Compression=none
#else
Compression=lzma2
SolidCompression=yes
#endif

[Messages]
WindowsVersionNotSupported=DENBOX AI cannot be installed on this PC. It needs Windows 11, or Windows 10 from version 2004 on, and a 64-bit processor from Intel or AMD. It does not run on PCs with an ARM processor, such as Snapdragon.

; Nothing of an older version stays between the new files. Chats and models are in another folder.
[InstallDelete]
Type: filesandordirs; Name: "{app}\runtime"; Check: Older
Type: filesandordirs; Name: "{app}\runtimes"; Check: Older
Type: filesandordirs; Name: "{app}\service"; Check: Older
Type: filesandordirs; Name: "{app}\tab"; Check: Older
Type: filesandordirs; Name: "{app}\contracts"; Check: Older
Type: filesandordirs; Name: "{app}\licences"; Check: Older
Type: filesandordirs; Name: "{app}\upstream"; Check: Older
Type: filesandordirs; Name: "{app}\web"; Check: Older
Type: filesandordirs; Name: "{app}\engine"; Check: Older
Type: files; Name: "{app}\*.dll"; Check: Older

[Files]
Source: "{#App}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\{#Name}"; Filename: "{app}\{#Name}.exe"

[Run]
Filename: "{app}\{#Name}.exe"; Description: "Open DENBOX AI"; Flags: postinstall nowait skipifsilent

[Code]
function Older(): Boolean;
begin
  Result := FileExists(ExpandConstant('{app}\{#Name}.exe'));
end;

// An open copy saves what was typed and closes. 1 is its answer that it could not; any other one means a damaged copy, which must not stop its own repair.
function Closed(): Boolean;
var Code: Integer;
begin
  Result := True;
  if Older() then
    if Exec(ExpandConstant('{app}\{#Name}.exe'), '--close', '', SW_SHOWNORMAL, ewWaitUntilTerminated, Code) then Result := Code <> 1;
end;

function InitializeSetup(): Boolean;
var Release: Cardinal;
begin
  Result := RegQueryDWordValue(HKLM, 'SOFTWARE\Microsoft\NET Framework Setup\NDP\v4\Full', 'Release', Release) and (Release >= 528040);
  if not Result then SuppressibleMsgBox('DENBOX AI needs .NET Framework 4.8, a part of Windows. Install the updates of Windows, then start this again.', mbError, MB_OK, IDOK);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  if not Closed() then Result := 'DENBOX AI is still open. Close its window, then try again.';
end;

// What to tell when not everything went. The code is that of service/leave.py: 9 says that the keys are gone. With any other one they can be left, also when Python did not start.
function Rest(Code: Integer; Data: String): String;
begin
  Result := '';
  if Code <> 9 then
    Result := #13#10#13#10 'Saved keys can still be in Windows. Open the Credential Manager, choose Windows Credentials, and remove the entries whose names begin with "DENBOX AI connection/".';
  if DirExists(Data) then
    Result := Result + #13#10#13#10 'Chats, files or models are left in ' + Data + '. You can delete this folder yourself.';
  if Result = '' then Result := #13#10#13#10 'Only a setting that DENBOX AI had made in Windows for itself is left.';
  Result := 'Not everything could be deleted.' + Result;
end;

// Asks after the usual question whether to uninstall. The answer is No unless the person chooses Yes, and without questions the data stays, too.
procedure CurUninstallStepChanged(Step: TUninstallStep);
var Data, More, Wish, Places: String; Code, I: Integer; Said: TExecOutput;
begin
  if Step <> usUninstall then Exit;
  if not Closed() then begin
    SuppressibleMsgBox('DENBOX AI is still open. Close its window, then uninstall it again.', mbError, MB_OK, IDOK);
    Abort;
  end;
  Data := ExpandConstant('{localappdata}\{#Name}');
  Wish := ExpandConstant('{param:data|ask}');
  if Wish = 'delete' then More := ' delete'
  else if (Wish = 'ask') and not UninstallSilent then   // also when the folder is gone already: keys can still be there
    if MsgBox('Delete your chats, files, downloaded models and saved keys, too?' #13#10#13#10 'Yes deletes them for good. This cannot be undone. The keys are those for Ollama and LM Studio and your token for Hugging Face, if you saved any.' #13#10#13#10 +
      'No keeps them on this PC: the keys in the Credential Manager of Windows, the rest in ' + Data + '. When you install DENBOX AI again, they are there again.', mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then More := ' delete';
  // The question can stand for long, and the app can be opened meanwhile. Nothing is deleted under an open app.
  if not Closed() then begin
    SuppressibleMsgBox('DENBOX AI is still open. Close its window, then uninstall it again.', mbError, MB_OK, IDOK);
    Abort;
  end;
  Code := 1;
  try
    if not ExecAndCaptureOutput(ExpandConstant('{app}\runtime\python.exe'), '-I -B -X utf8 "' + ExpandConstant('{app}\service\leave.py') + '" "' + Data + '"' + More, '', SW_SHOWNORMAL, ewWaitUntilTerminated, Code, Said) then Code := 1;
  except
    Log(GetExceptionMessage);
  end;
  if More = '' then Exit;
  if Code <> 0 then SuppressibleMsgBox(Rest(Code, Data), mbError, MB_OK, IDOK);
  Places := '';
  for I := 0 to GetArrayLength(Said.StdOut) - 1 do Places := Places + #13#10 + Said.StdOut[I];
  if Places <> '' then
    SuppressibleMsgBox('Some of your chats, files or models are still here:' + #13#10 + Places + #13#10#13#10 'DENBOX AI only had a link to each of these places. To delete what is there for good, delete it yourself.', mbInformation, MB_OK, IDOK);
end;
