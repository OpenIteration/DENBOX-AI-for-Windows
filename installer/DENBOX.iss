; Installs DENBOX AI for one person, without an administrator. Made by package.ps1 with the Inno Setup of parts.json.
#ifndef App
  #error Run package.ps1
#endif
#define Name "DENBOX AI"
#if DirExists(App + "\builtin") && !Defined(Builtin)
  #error The lines about the built-in engine are missing, see tools\builtin.py
#endif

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
; An update removes the old program first, so Cancel in the middle would leave no app at all. Before that, it can be cancelled
AllowCancelDuringInstall=no
SetupIconFile=..\host\app.ico
UninstallDisplayIcon={app}\{#Name}.exe
UninstallDisplayName={#Name}
SetupMutex=DENBOX AI setup
; The app closes itself, see Closed below
CloseApplications=no
RestartApplications=no
OutputDir={#Out}
#ifdef OutName
OutputBaseFilename={#OutName}
#else
OutputBaseFilename=DENBOX-AI-{#Version}-Windows-x64-Setup
#endif
; The page before anything is installed: the terms for the Microsoft code inside Python's programs. The same file goes into the folder of the app and the ZIP.
; Without questions (/VERYSILENT) there is no page; the file says that installing it means agreeing.
LicenseFile={#App}\TERMS.txt
WizardStyle=modern
; The same files give the same installer, whenever and wherever it is made
TouchDate=2026-01-01
TouchTime=00:00
TimeStampsInUTC=yes
#ifdef Slice
; Files Setup-1.bin and so on beside Setup.exe. They have to lie together in one folder
DiskSpanning=yes
#ifndef OutName
  #error Setup looks for its pieces by their name, so say OutName
#endif
DiskSliceSize={#Slice}
#endif
#ifdef Quick
Compression=none
#else
Compression=lzma2
SolidCompression=yes
#endif

[Messages]
WindowsVersionNotSupported=DENBOX AI cannot be installed on this PC. It needs Windows 11, or Windows 10 from version 2004 on, and a 64-bit processor from Intel or AMD. It does not run on PCs with an ARM processor, such as Snapdragon.

; The large files of the built-in engine come first: if one of them cannot be written, the older version is still whole. Then the older program goes, see ClearOld.
[Code]
var
  ModelNames, ModelHashes: TArrayOfString; ModelSizes: array of Int64; ModelWanted: array of Boolean;
  ModelCount: Integer; Ours: String; Cleared: Boolean; Looking: TOutputProgressWizardPage;

// Called by the lines that tools/builtin.py makes from the manifest.
procedure AddModel(Name, Size, Hash: String);
begin
  ModelCount := ModelCount + 1;
  SetArrayLength(ModelNames, ModelCount); SetArrayLength(ModelHashes, ModelCount); SetArrayLength(ModelSizes, ModelCount); SetArrayLength(ModelWanted, ModelCount);
  ModelNames[ModelCount - 1] := Name; ModelHashes[ModelCount - 1] := Hash; ModelSizes[ModelCount - 1] := StrToInt64(Size); ModelWanted[ModelCount - 1] := True;
end;

// Whether this file is written. LookAtModels has found it out before.
function Wanted(Number: Integer): Boolean;
begin
  Result := (Number >= ModelCount) or ModelWanted[Number];
end;

#ifdef Builtin
  #include Builtin
#endif
#ifndef Program
  #define Program "300000000"
#endif

[Files]
#ifdef Slice
Source: "pieces-begin.txt"; Flags: dontcopy solidbreak
#endif
Source: "{#App}\*"; Excludes: "\builtin\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs; BeforeInstall: ClearOld
#ifdef Builtin
Source: "{#App}\builtin\*"; Excludes: "*.gguf"; DestDir: "{app}\builtin"; Flags: ignoreversion
#endif
#ifdef Slice
Source: "pieces-end.txt"; Flags: dontcopy solidbreak
#endif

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

// An installer in pieces, before anything is changed: whether all of them lie beside it, and those with the program are whole. '' when it is so. Every piece but the last one is full,
// the first one less the size of Setup.exe; package.ps1 checks that rule on what it has made.
function Pieces(): String;
#ifdef Slice
var Number: Integer; Piece: String; Size: Int64;
#endif
begin
  Result := '';
#ifdef Slice
  Number := 0;
  repeat
    Number := Number + 1;
    Piece := '{#OutName}-' + IntToStr(Number) + '.bin';
    if not FileSize64(ExpandConstant('{src}\') + Piece, Size) then begin
      Result := 'The file ' + Piece + ' is missing. It has to be in the same folder as this installer. Nothing was changed. Download it, then try again.';
      Exit;
    end;
  until Size + 8000000 < StrToInt64('{#Slice}');
  try
    ExtractTemporaryFile('pieces-begin.txt');
    ExtractTemporaryFile('pieces-end.txt');
  except
    Log(GetExceptionMessage);
    Result := 'A file of this installer that ends in .bin is damaged. Nothing was changed. Download those files again, then try again.';
  end;
#endif
end;

// Nothing of an older version stays between the new files. Chats and models are in another folder, and the built-in engine is looked after in CurStepChanged. Called before every file.
procedure ClearOld();
var Old: String; I: Integer;
begin
  if Cleared then Exit;
  // Until now minutes can have gone by with the large files, and the app can have been opened again. Nothing is deleted under an open app.
  while not Closed() do
    if SuppressibleMsgBox('DENBOX AI is open again. Close its window, then go on.', mbError, MB_RETRYCANCEL, IDCANCEL) <> IDRETRY then Abort;
  Cleared := True;
  if not Older() then Exit;
  Old := 'runtime|runtimes|tab|service|contracts|licences|upstream|web|engine|';
  while Old <> '' do begin
    I := Pos('|', Old);
    DelTree(ExpandConstant('{app}\') + Copy(Old, 1, I - 1), True, True, True);
    Delete(Old, 1, I);
  end;
  DelTree(ExpandConstant('{app}\*.dll'), False, True, False);
end;

// Free bytes that are needed: all that is written, with the new files beside the old ones for a moment, and 1 GB that Windows keeps. '' when there is enough, or Windows does not say.
function Room(): String;
var Place: String; Left, Total, Need: Int64; I: Integer;
begin
  Result := '';
  Need := StrToInt64('{#Program}') + 1073741824;
  for I := 0 to ModelCount - 1 do if ModelWanted[I] then Need := Need + ModelSizes[I];
  Place := ExpandConstant('{localappdata}');
  if GetSpaceOnDisk64(Place, Left, Total) and (Left < Need) then
    Result := 'DENBOX AI needs ' + IntToStr(Need div 1048576) + ' MB of free space on the disk ' + ExtractFileDrive(Place) + ', and ' + IntToStr(Left div 1048576) + ' MB are free. Nothing was changed. Make room, then try again.';
end;

// A large file that is there already, byte for byte, is left alone: an update with the same model is quick, and a repair writes only what is damaged.
procedure LookAtModels();
var I: Integer; Place: String; Size: Int64;
begin
  ModelCount := 0;
#ifdef Builtin
  Models();
#endif
  Looking.Show;
  try
    for I := 0 to ModelCount - 1 do begin
      Place := ExpandConstant('{app}\builtin\') + ModelNames[I];
      Looking.SetText('Checking the built-in engine that is there already...', ''); Looking.SetProgress(I, ModelCount);
      try
        if FileExists(Place) and FileSize64(Place, Size) and (Size = ModelSizes[I]) then ModelWanted[I] := CompareText(GetSHA256OfFile(Place), ModelHashes[I]) <> 0;
      except
        Log(GetExceptionMessage);   // it cannot be read, so it is written anew
      end;
    end;
  finally
    Looking.Hide;
  end;
end;

procedure InitializeWizard();
begin
  Looking := CreateOutputProgressPage('Preparing', 'This can take a minute. Nothing is changed yet.');
end;

function InitializeSetup(): Boolean;
var Release: Cardinal;
begin
  Result := RegQueryDWordValue(HKLM, 'SOFTWARE\Microsoft\NET Framework Setup\NDP\v4\Full', 'Release', Release) and (Release >= 528040);
  if not Result then SuppressibleMsgBox('DENBOX AI needs .NET Framework 4.8, a part of Windows. Install the updates of Windows, then start this again.', mbError, MB_OK, IDOK);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := Pieces();
  if Result <> '' then Exit;
  if not Closed() then Result := 'DENBOX AI is still open. Close its window, then try again.';
  if Result <> '' then Exit;
  LookAtModels();
  Result := Room();
end;

// A model of an older version, or a part of one, is not needed any more. It goes only now that everything new is there.
procedure CurStepChanged(Step: TSetupStep);
var Found: TFindRec; Folder: String;
begin
  if (Step <> ssPostInstall) or (Ours = '') then Exit;
  Folder := ExpandConstant('{app}\builtin\');
  if FindFirst(Folder + '*', Found) then
    try
      repeat
        if (Found.Attributes and FILE_ATTRIBUTE_DIRECTORY = 0) and (Pos('|' + Lowercase(Found.Name) + '|', Lowercase(Ours)) = 0) then DeleteFile(Folder + Found.Name);
      until not FindNext(Found);
    finally
      FindClose(Found);
    end;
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
