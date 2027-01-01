# Card W57, only on GitHub's own Windows machine: the files of package.ps1 as a person would use them. The person is an ordinary Windows user whose name has a
# space and an umlaut, and so have the folders. An administrator only makes that user, looks and presses buttons for them, and removes them again.
# -Earlier: the published installer of the version before, to go from it to this one and back (installer\trial.ps1).
param($Earlier)
. "$PSScriptRoot\..\engines\ordinary.ps1"
$user = 'Jörg Müller'   # instead of the one that ordinary.ps1 names
$root = Split-Path $PSScriptRoot; $dist = "$root\out\dist"; $seen = "$root\out\package"; $place = 'C:\denbox package'
$version = [regex]::Match((Get-Content "$root\Common.props" -Raw), '<Version>([\d.]+)</Version>').Groups[1].Value
$setup = "$place\$((Get-Item "$dist\*-Setup.exe").Name)"; $packed = "$place\$((Get-Item "$dist\*.zip", "$dist\*.zip.001" -ErrorAction SilentlyContinue).Name -replace '\.001$', '')"; $older = "$place\DENBOX-AI-0.0.9-Windows-x64-Setup.exe"
if (Test-Path $place) { throw "$place is there already" }
New-Item $place, $seen -ItemType Directory -Force | Out-Null
function Is($ok, $name, $got) { if ($ok) { Write-Host "  ok    $name  $got" } else { Write-Host "  FAIL  $name  $got"; $script:bad = $true; $script:reds += "$name  $got" } }
function Wait-For($what, $seconds = 60) { for ($i = 0; $i -lt $seconds * 5; $i++) { if (& $what) { return $true }; Start-Sleep -Milliseconds 200 }; return $false }

Add-Type -AssemblyName System.Drawing, System.Windows.Forms, Microsoft.VisualBasic
Add-Type 'using System; using System.Collections.Generic; using System.Runtime.InteropServices; using System.Text; public static class Win {
  delegate bool Each(IntPtr h, IntPtr x);
  [DllImport("user32.dll")] static extern bool EnumWindows(Each each, IntPtr x);
  [DllImport("user32.dll")] static extern bool EnumChildWindows(IntPtr h, Each each, IntPtr x);
  [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll")] static extern bool IsWindowEnabled(IntPtr h);
  [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern IntPtr SendMessageTimeoutW(IntPtr h, uint m, IntPtr a, StringBuilder b, uint how, uint ms, out IntPtr back);
  [DllImport("user32.dll")] public static extern bool PostMessageW(IntPtr h, uint m, IntPtr a, IntPtr b);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  static string Text(IntPtr h) { var t = new StringBuilder(4096); IntPtr back; SendMessageTimeoutW(h, 0xD, (IntPtr)4096, t, 2, 2000, out back); return t.ToString(); }
  static List<IntPtr> All(IntPtr parent) { var l = new List<IntPtr>(); Each each = (h, x) => { if (IsWindowVisible(h)) l.Add(h); return true; }; if (parent == IntPtr.Zero) EnumWindows(each, parent); else EnumChildWindows(parent, each, IntPtr.Zero); return l; }
  // The first window with this title that also shows this text.
  public static IntPtr Find(string title, string text) { foreach (var h in All(IntPtr.Zero)) if (Text(h).StartsWith(title) && (text == "" || Says(h).Contains(text))) return h; return IntPtr.Zero; }
  public static string Says(IntPtr h) { var t = new List<string>(); foreach (var c in All(h)) t.Add(Text(c)); return string.Join(" | ", t); }
  public static bool Press(IntPtr h, string button) { foreach (var c in All(h)) if (Text(c).Replace("&", "") == button) return PostMessageW(c, 0xF5, IntPtr.Zero, IntPtr.Zero); return false; }
  // Whether a button can be pressed: 1 or 0, and -1 when there is none.
  public static int Usable(IntPtr h, string button) { if (h != IntPtr.Zero) foreach (var c in All(h)) if (Text(c).Replace("&", "") == button) return IsWindowEnabled(c) ? 1 : 0; return -1; }
  public static string Titles() { var t = new List<string>(); foreach (var h in All(IntPtr.Zero)) if (Text(h) != "") t.Add(Text(h)); return string.Join(" | ", t); } }'
# How little room was left on the disk while something ran.
Add-Type 'using System.IO; using System.Threading; public static class Disk {
  static long low; static Timer timer; static long Free() { return new DriveInfo("C").AvailableFreeSpace; }
  public static string Begin() { low = Free(); timer = new Timer(x => { long f = Free(); if (f < low) low = f; }, null, 0, 50); return low.ToString(); }
  public static string End() { timer.Dispose(); long f = Free(); return (f < low ? f : low).ToString(); } }'   # words, because PowerShell stumbled over a number from here
function Measure-It($name, $what) {
  $free = [long][Disk]::Begin(); $watch = [Diagnostics.Stopwatch]::StartNew(); $wrong = $null
  try { . $what } catch { $wrong = $_ }
  $seconds = [math]::Round($watch.Elapsed.TotalSeconds, 1); $low = [long][Disk]::End()
  Write-Host "  info  ${name}: $seconds s, $($free - $low) bytes more in use at most, $($free - [IO.DriveInfo]::new('C').AvailableFreeSpace) afterwards"
  if ($wrong) { throw $wrong }
}
function Screen($name) {
  $b = [Windows.Forms.Screen]::PrimaryScreen.Bounds; $image = New-Object Drawing.Bitmap $b.Width, $b.Height
  $g = [Drawing.Graphics]::FromImage($image); $g.CopyFromScreen(0, 0, 0, 0, $image.Size); $g.Dispose(); $image.Save("$seen\$name.png"); $image.Dispose()
}
function Front($title) {
  try { [Microsoft.VisualBasic.Interaction]::AppActivate($title) } catch { $null = [Win]::SetForegroundWindow($window) }
  Is (Wait-For { [Win]::GetForegroundWindow() -eq $window } 5) "$title is in front"
}
# Waits for a window, takes a picture and gives its handle.
function Get-Window($title, $text, $name, $seconds = 90) {
  $script:window = [IntPtr]::Zero
  $ok = Wait-For { $script:window = [Win]::Find($title, $text); $window -ne [IntPtr]::Zero } $seconds
  Start-Sleep 1
  Screen $name
  Is $ok "the window: $name" $(if ($ok) { [Win]::Says($window) -replace '\s+', ' ' } else { "there are only: $([Win]::Titles())" })
  if (!$ok) { throw "No window $name" }
  Front $title
}
# As a double click by this person: nothing is read and nothing is waited for.
function Start-AsThem($program, $arguments = '') {
  $i = [Diagnostics.ProcessStartInfo]::new($program, $arguments); $i.UserName = $user; $i.Domain = $env:COMPUTERNAME; $i.Password = $password; $i.LoadUserProfile = $true
  $i.UseShellExecute = $false; $i.WorkingDirectory = $env:SystemRoot
  return [Diagnostics.Process]::Start($i)
}
function Install($file, $name) { Measure-It $name { $null = Invoke-AsThem $file "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /LOG=`"$place\logs\$name.txt`"" 10 }; Is ($theirs.ExitCode -eq 0) $name $theirs.ExitCode }
function Theirs { @(Get-CimInstance Win32_Process | Where-Object { "$($_.ExecutablePath)".StartsWith("$folder\", 'OrdinalIgnoreCase') -or "$($_.CommandLine)".Contains("$data\webview") }) }
function Starts { if (Test-Path "$data\host.log") { @(@(Get-Content "$data\host.log") -match 'page has the chats').Count } else { 0 } }   # the inner @: one line alone would give yes or no, and that counts as one
function Wait-Open($before, $name) {
  Is (Wait-For { (Starts) -gt $before } 90) "$name opens and has the chats" $(if (Test-Path "$data\host.log") { @(Get-Content "$data\host.log")[-1] })
  $script:window = [Win]::Find('DENBOX AI', ''); Start-Sleep 1; Screen $name
}
function Close-It($name) {
  $null = [Win]::PostMessageW([Win]::Find('DENBOX AI', ''), 0x10, [IntPtr]::Zero, [IntPtr]::Zero)
  Is (Wait-For { !(Theirs) } 30) "$name closes and leaves no program" ((Theirs).Name -join ', ')
  Is (@(Get-Content "$data\host.log")[-1] -match '  end$') 'in order' @(Get-Content "$data\host.log")[-1]
}
function Draft { "$(& $py -X utf8 -B -c "import sqlite3,sys; print(sqlite3.connect(sys.argv[1]).execute('select draft from rooms').fetchall())" "$data\data\history.db")" }
function Compare-List($where, $name) { $watch = [Diagnostics.Stopwatch]::StartNew(); $said = (& $py -X utf8 -B "$root\tools\package.py" verify $where) -join '; '; Is (!$LASTEXITCODE) "${name}: the files are those of SHA256SUMS.txt" "$said  $([math]::Round($watch.Elapsed.TotalSeconds, 1)) s" }

# One part after the other, the cheap ones first. A part that fails does not stop the others: each one makes what it needs by itself, says how long it took, and what it leaves running is
# stopped. When the time is nearly up, the rest is named as not tried, so that the list is whole before GitHub ends the run.
$clock = [Diagnostics.Stopwatch]::StartNew(); $script:all = 0
function Say-It($line) { if ($env:GITHUB_STEP_SUMMARY) { $line | Add-Content $env:GITHUB_STEP_SUMMARY } }
Say-It "| Part | Result | Seconds |`n|---|---|---|"
function Left { @(Get-CimInstance Win32_Process | Where-Object { $p = $_; @("$place\", "$folder\", 'S:\') | Where-Object { $_ -ne '\' -and "$($p.ExecutablePath)".StartsWith($_, 'OrdinalIgnoreCase') } }) }
function Step($part, $what) {
  $began = $clock.Elapsed.TotalSeconds
  Write-Host "`n$part"
  $script:reds = @(); $script:bad = $false
  if ($clock.Elapsed.TotalMinutes -gt 40) { Is $false "$part was tried" 'no, the time is up' }
  else {
    try { . $what } catch { Is $false "$part ran to its end" "$_ $($_.InvocationInfo.PositionMessage)" }
    if ($bad) { try { Screen "failure in $part" } catch { Write-Host "  info  no picture: $_" } }
  }
  Left | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
  $took = [math]::Round($clock.Elapsed.TotalSeconds - $began)
  Write-Host "  $(if ($bad) { "RED   $($reds.Count) point(s)" } else { 'green' })  $took s  $part"
  Say-It "| $part | $(if ($bad) { 'RED: ' + (($reds -join '; ') -replace '[|\s]+', ' ') } else { 'ok' }) | $took |"
  if ($bad) { $script:all++; Write-Host "::error title=${part}::$(($reds -join '; ') -replace '\s+', ' ')" }
}
function Listed { @(Get-ItemProperty "Registry::HKEY_USERS\$sid\Software\Microsoft\Windows\CurrentVersion\Uninstall\*" -ErrorAction SilentlyContinue | Where-Object DisplayName -eq 'DENBOX AI') }
function Need-App { if (!(Test-Path $uninstall)) { Install $setup 'installed for this part' } }
function Need-Chats {
  if (Test-Path "$data\data\history.db") { return }
  Need-App
  $before = Starts; $null = Start-AsThem "$app\DENBOX AI.exe"; Wait-Open $before 'the app, once for this part'; Close-It 'the app, once for this part'
}

try {
Step 'the texts and the rules' {
  foreach ($file in 'test_package.py', 'test_page.py') { & $py -X utf8 -B -m unittest discover -s "$root\tests" -p $file; Is (!$LASTEXITCODE) $file "exit code $LASTEXITCODE" }
}
Step 'the host, with stand-ins' { & "$root\out\checks\Checks.exe" --installer "$root\out\app"; Is (!$LASTEXITCODE) 'the uninstaller is no open app, and missing files are named' "exit code $LASTEXITCODE" }
Step 'the files to give out' {
  Get-Content "$dist\SHA256SUMS.txt" | ForEach-Object { $hash, $file = $_ -split '  ', 2; if ($file -like '*.zip' -and (Test-Path "$dist\$file.001")) { return }; Is ((Get-FileHash "$dist\$file" -Algorithm SHA256).Hash -eq $hash) "the hash of $file" $hash }
  Get-ChildItem $dist | ForEach-Object { Is ($_.Length -lt 2147483648) "$($_.Name) is smaller than 2 GiB" "$($_.Length) bytes" }
  # The lines of READ ME, as a person copies them. Only the folder differs, and in a private test the names.
  $sliced = Test-Path "$dist\*.zip.001"   # then the ZIP is there in pieces, and READ ME speaks of it whole: the next part
  $lines = @([regex]::Matches((Get-Content "$PSScriptRoot\READ ME.txt" -Raw), 'Get-FileHash ".*?"').Value)
  $found = $lines | ForEach-Object { $line = $_.Replace('$HOME\Downloads', $dist); if (Get-Item "$dist\*Extended*") { $line = $line.Replace('-Windows', '-Extended-Windows') }; if ($sliced -and $line -match '\.zip') { return }; if (Get-Item "$dist\*PRIVATE-TEST*") { $line = $line.Replace('-x64', '-x64-PRIVATE-TEST') }; (Invoke-Expression $line).Hash }
  Is ($lines.Count -eq 2 -and @($found | Where-Object { $_ -and (Get-Content "$dist\SHA256SUMS.txt" -Raw) -match $_ }).Count -eq $(if ($sliced) { 1 } else { 2 })) 'the lines of READ ME give the hashes of the list' ($found -join ', ')
}
Copy-Item $dist\* $place
if (Test-Path "$packed.001") {
  Step 'the ZIP from its pieces' {
    $line = [regex]::Match((Get-Content "$PSScriptRoot\READ ME.txt" -Raw), 'cd "\$HOME\\Downloads"; cmd /c "copy /b .*?"').Value.Replace('$HOME\Downloads', $place)
    if (Get-Item "$dist\*Extended*") { $line = $line.Replace('-Windows', '-Extended-Windows') }; if (Get-Item "$dist\*PRIVATE-TEST*") { $line = $line.Replace('-x64', '-x64-PRIVATE-TEST') }
    Push-Location; try { Invoke-Expression $line | Out-Null } finally { Pop-Location }
    $hash = (Get-FileHash $packed -Algorithm SHA256).Hash; Is ((Get-Content "$dist\SHA256SUMS.txt" -Raw) -match "$hash  $([regex]::Escape((Split-Path $packed -Leaf)))") 'the line of READ ME joins them, and the hash of the whole one is on the list' $hash
  }
  Remove-Item "$packed.0*"
}
New-Item "$place\logs" -ItemType Directory | Out-Null
Step 'two installers for this check' {
  # An older version: the same app with two files that the new one does not have, one other file that differs, and an own number.
  # Its built-in engine is a tiny file that only looks like one.
  robocopy "$root\out\app" "$place\older" /E /XD "$root\out\app\builtin" /NFL /NDL /NJH /NJS /NP | Out-Null
  'old' | Set-Content "$place\older\service\left_over.py"; 'old' | Set-Content "$place\older\left-over.dll"; 'old' | Set-Content "$place\older\NOTICES.txt"
  & $py -X utf8 -B "$root\tools\builtin.py" made-up "$place\older\builtin" 1; & $py -X utf8 -B "$root\tools\builtin.py" lines "$place\older\builtin" "$place\older.iss"
  & "$root\out\inno\ISCC.exe" /Qp /DQuick /DVersion=0.0.9 "/DBuiltin=$place\older.iss" "/DApp=$place\older" "/DOut=$place" "$PSScriptRoot\DENBOX.iss"; Is (!$LASTEXITCODE) 'an older version' "exit code $LASTEXITCODE"
  # One that asks for a Windows of the future, to see what a person reads who has the wrong PC.
  (Get-Content "$PSScriptRoot\DENBOX.iss" -Raw).Replace('MinVersion=10.0.19041', 'MinVersion=10.0.65000') | Set-Content "$PSScriptRoot\refuses.iss" -NoNewline
  & "$root\out\inno\ISCC.exe" /Qp /DQuick /DVersion=0.0.8 "/DBuiltin=$place\older.iss" "/DApp=$place\older" "/DOut=$place" "$PSScriptRoot\refuses.iss"; Is (!$LASTEXITCODE) 'one that refuses this Windows' "exit code $LASTEXITCODE"
  Remove-Item "$PSScriptRoot\refuses.iss"
}
# All that follows needs this person. Without them the check ends here.
New-Them
Grant-Them $place RX; Grant-Them "$place\logs" M
$null = Invoke-AsThem "$env:SystemRoot\System32\cmd.exe" '/d /c exit' 2   # Windows makes their folder at the first program
$folder = (Get-CimInstance Win32_UserProfile | Where-Object SID -eq $sid).LocalPath
if (!$folder) { throw 'The person has no folder' }
$app = "$folder\AppData\Local\Programs\DENBOX AI"; $data = "$folder\AppData\Local\DENBOX AI"; $uninstall = "$app\unins000.exe"; $entry = "$folder\AppData\Roaming\Microsoft\Windows\Start Menu\Programs\DENBOX AI.lnk"
Step 'the person' { Is (!(Get-LocalGroupMember -SID 'S-1-5-32-544' | Where-Object { $_.SID.Value -eq $sid })) 'is no administrator' $folder }

Step 'a PC that does not fit' {
  $null = Start-AsThem "$place\DENBOX-AI-0.0.8-Windows-x64-Setup.exe"
  $script:window = [IntPtr]::Zero
  Is (Wait-For { $script:window = [Win]::Find('', 'cannot be installed on this PC'); $window -ne [IntPtr]::Zero } 30) 'the installer says what it needs' $(if ($window -ne [IntPtr]::Zero) { [Win]::Says($window) -replace '\s+', ' ' } else { "there are only: $([Win]::Titles())" })
  Screen 'refuses'; if ($window -ne [IntPtr]::Zero) { $null = [Win]::Press($window, 'OK') }
  Is (Wait-For { !(Get-Process -Name 'DENBOX-AI-0.0.8*' -ErrorAction SilentlyContinue) } 10) 'and it ends' ''
}
Step 'the program alone, as Windows opens it inside a ZIP' {
  $alone = "$folder\AppData\Local\Temp\alone"; New-Item $alone -ItemType Directory -Force | Out-Null
  Copy-Item "$root\out\app\DENBOX AI.exe" $alone
  $null = Start-AsThem "$alone\DENBOX AI.exe"
  Get-Window 'DENBOX AI' 'Extract All' 'alone' 30; $null = [Win]::Press($window, 'OK')
  Is (Wait-For { !(Theirs) } 10) 'it ends after the message' ((Theirs).Name -join ', ')
}
Step 'the ZIP on a stick, a made-up disk without rights' {
  $stick = "$place\stick.vhd"
  try {
    "create vdisk file=`"$stick`" maximum=900 type=expandable", "select vdisk file=`"$stick`"", 'attach vdisk', 'create partition primary', 'format fs=exfat quick label=STICK', 'assign letter=S' | Set-Content "$place\make.txt"
    $said = diskpart /s "$place\make.txt"; if ($LASTEXITCODE -or !(Test-Path 'S:\')) { throw "No made-up stick: $said" }
    Write-Host '  info  the stick is there'
    # Only the two engines stay out: the app opens without them, and names every other file that is missing.
    # Without /R and /W, robocopy tries a file that fails a million times, half a minute apart.
    $said = robocopy "$root\out\app" 'S:\DENBOX AI' /E /XD "$root\out\app\engine" "$root\out\app\builtin" /R:2 /W:2 /NFL /NDL /NJH /NJS /NP; if ($LASTEXITCODE -ge 8) { throw "The stick could not be filled: $($said -join ' ')" }
    Write-Host '  info  the stick is filled'
    $before = Starts
    $null = Start-AsThem 'S:\DENBOX AI\DENBOX AI.exe'
    Write-Host '  info  started from the stick'
    Get-Window 'DENBOX AI' 'USB sticks' 'stick' 30; $null = [Win]::Press($window, 'OK')
    Is (Wait-For { !@(Get-Process -Name 'DENBOX AI' -ErrorAction SilentlyContinue) } 10) 'it ends after the message' ''
    Is ((Starts) -eq $before) 'and no window was opened before it' (Starts)
  }
  finally {
    Left | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    "select vdisk file=`"$stick`"", 'detach vdisk' | Set-Content "$place\gone.txt"; $null = diskpart /s "$place\gone.txt"
  }
}

Step 'the new version over an older one that is open' {
  Install $older 'the older version installs without questions'
  Is ((Test-Path "$app\service\left_over.py") -and (Test-Path "$app\left-over.dll")) 'it is in the folder of this person' $app
  $before = Starts
  $null = Start-AsThem "$app\DENBOX AI.exe"
  Wait-Open $before 'the older version'
  Front 'DENBOX AI'; Start-Sleep 1
  [Windows.Forms.SendKeys]::SendWait('Typed before the update')
  Start-Sleep 1
  $null = Start-AsThem $setup   # as with a double click
  Get-Window 'Setup - DENBOX AI' 'agreement' 'setup-terms'
  function Next-Usable { foreach ($name in 'Next >', 'Next') { $is = [Win]::Usable($window, $name); if ($is -ge 0) { return $is } }; return -1 }
  Is ([Win]::Says($window) -match 'Microsoft Distributable Code') 'the first page shows the terms for the Microsoft code inside Python' ''
  Is ((Next-Usable) -eq 0) 'and nothing goes on without a yes' (Next-Usable)
  Is ([Win]::Press($window, 'I accept the agreement')) 'a yes'
  Is (Wait-For { (Next-Usable) -eq 1 } 10) 'then one can go on' (Next-Usable)
  Is ([Win]::Press($window, 'Next >') -or [Win]::Press($window, 'Next')) 'on'
  Get-Window 'Setup - DENBOX AI' '' 'setup-1'
  Is (Wait-For { [Win]::Usable($window, 'Install') -eq 1 } 10) 'the button to install' ''
  Is ([Win]::Press($window, 'Install')) 'one press'
  $before = Starts
  $script:cancel = @()
  $null = Wait-For { $script:cancel += [Win]::Usable([Win]::Find('Setup - DENBOX AI', 'Please wait while Setup installs'), 'Cancel'); [Win]::Find('Setup - DENBOX AI', 'Finish') -ne [IntPtr]::Zero } 600
  $seenThere = @($cancel | Where-Object { $_ -ge 0 })
  Is ($seenThere.Count -and !($seenThere -contains 1)) 'while the files change, Cancel cannot be pressed' "looked $($cancel.Count) times, $($seenThere.Count) times at the button"
  Get-Window 'Setup - DENBOX AI' 'Finish' 'setup-2' 20
  Is (@((Get-Content "$data\host.log") -match 'closed by the installer').Count -eq 1 -and (Get-Content "$data\host.log")[-1] -match '  end$') 'the open app was closed in order' (Get-Content "$data\host.log")[-1]
  Is ((Draft).Contains('Typed before the update')) 'the typed text is still there' (Draft)
  Is ([Win]::Press($window, 'Finish')) 'and one more'
  Wait-Open $before 'the new version'
  $keys = Listed
  Is ($keys.Count -eq 1 -and $keys.DisplayVersion -eq $version) 'Windows lists it once under the installed apps' $keys.DisplayVersion
  Is ("$($keys.UninstallString)".Trim('"') -eq $uninstall) 'with its uninstaller' $keys.UninstallString
  Write-Host "  info  it takes $((Get-ChildItem $app -Recurse -File | Measure-Object Length -Sum).Sum) bytes on the disk"
  Is (Test-Path $entry) 'and in the Start menu of this person'
  Is (!(Get-ItemProperty 'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*', 'HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*' -ErrorAction SilentlyContinue | Where-Object DisplayName -like 'DENBOX*') -and !(Test-Path "$env:ProgramData\Microsoft\Windows\Start Menu\Programs\DENBOX AI.lnk")) 'and nothing for others'
  Close-It 'the new version'
  Compare-List $app 'installed, after it was used'
  Is ((Get-FileHash "$app\TERMS.txt").Hash -eq (Get-FileHash "$PSScriptRoot\TERMS.txt").Hash) 'the terms are beside the app, the same as on the page' "$app\TERMS.txt"
}
Step 'the built-in engine: a repair, an update with the same model, and one that is not wanted any more' {
  Install $setup 'the new version installs without questions'
  $model = Get-Item "$app\builtin\*.gguf" | Sort-Object Length | Select-Object -First 1
  $which = { (fsutil file queryfileid $model.FullName) -replace '.*(0x\w+).*', '$1' }; $before = & $which
  'left' | Set-Content "$app\builtin\older.gguf"
  Install $setup 'the same version over it'
  Is ((& $which) -eq $before) 'a model that is there already is not written again' $before
  Is (!(Test-Path "$app\builtin\older.gguf")) 'one of an older version goes'
  $file = [IO.File]::Open($model.FullName, 'Open', 'ReadWrite'); $half = [long]($file.Length / 2); $file.Position = $half; $byte = $file.ReadByte(); $file.Position = $half; $file.WriteByte($byte -bxor 1); $file.Close()   # the size stays
  Is (((& $py -X utf8 -B "$root\tools\package.py" verify $app) -join '; ').StartsWith('changed: builtin/')) 'it is damaged now'
  Install $setup 'the same version repairs it'
  Compare-List $app 'after the repair'
}
Step 'the app is opened again while the installer looks at the model' {
  Need-App
  if ((Get-Item "$app\builtin\*.gguf" | Measure-Object Length -Sum).Sum -lt 1GB) { Write-Host '  NOT TRIED: the model is so small that there is no time for it'; return }
  $said = { @((Get-Content "$data\host.log" -ErrorAction SilentlyContinue) -match 'closed by the installer').Count }
  $before = Starts; $null = Start-AsThem "$app\DENBOX AI.exe"; Wait-Open $before 'the app before the update'; $count = & $said
  $setting = Start-AsThem $setup '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART'
  Is (Wait-For { (& $said) -gt $count -and !@(Get-Process -Name 'DENBOX AI' -ErrorAction SilentlyContinue) } 120) 'the installer closes it' (& $said)
  $before = Starts; $null = Start-AsThem "$app\DENBOX AI.exe"; Is (Wait-For { (Starts) -gt $before } 60) 'it is open again' "the installer still runs: $(!$setting.HasExited)"
  Is $setting.WaitForExit(600000) 'the installer comes to its end' ''; Is ($setting.ExitCode -eq 0) 'without a fault' $setting.ExitCode
  Is ((& $said) -eq $count + 2) 'it closed the app a second time, before the old program went' "$count, then $(& $said)"
  Compare-List $app 'the app after it'
}
Step 'an installer without all of its pieces' {
  $bins = @(Get-Item "$place\*-Setup-*.bin" | Sort-Object { [int]($_.BaseName -replace '.*-', '') })
  if (!$bins) { Write-Host '  NOT TRIED: this installer is one file'; return }
  Need-App
  foreach ($how in 'missing', 'cut off') {
    $few = "$place\few-$($how.Replace(' ', '-'))"; New-Item $few -ItemType Directory | Out-Null; Copy-Item $setup $few
    $bins[0..($bins.Count - 2)] | ForEach-Object { New-Item "$few\$($_.Name)" -ItemType HardLink -Value $_.FullName | Out-Null }
    if ($how -eq 'cut off') { $from = [IO.File]::OpenRead($bins[-1].FullName); $to = [IO.File]::Create("$few\$($bins[-1].Name)"); $part = [byte[]]::new(50000000); $n = $from.Read($part, 0, $part.Length); $to.Write($part, 0, $n); $from.Close(); $to.Close() }
    $null = Invoke-AsThem "$few\$(Split-Path $setup -Leaf)" "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /LOG=`"$place\logs\piece-$($how.Replace(' ', '-')).txt`"" 5
    Is ($theirs.ExitCode -ne 0) "a piece that is ${how}: it stops" $theirs.ExitCode
    Is ((Get-Content "$place\logs\piece-$($how.Replace(' ', '-')).txt" -Raw) -match 'Nothing was changed') 'and says so' ''
    Compare-List $app 'the app that is there'
    Remove-Item $few -Recurse -Force
  }
}
Step 'uninstalling by hand, with the usual answers' {
  Need-App; Need-Chats; $had = Draft
  # Two entries for browsers as if they had been allowed: ours in Chrome, and one of another copy in Edge. No browser is started.
  $ours, $theirs_ = 'Google\Chrome', 'Microsoft\Edge' | ForEach-Object { "Registry::HKEY_USERS\$sid\Software\$_\NativeMessagingHosts\local.denbox.tab" }
  $null = New-Item $ours -Force -Value "$data\data\shared-tab\local.denbox.tab.json"; $null = New-Item $theirs_ -Force -Value 'C:\elsewhere\local.denbox.tab.json'
  $null = Start-AsThem $uninstall
  Get-Window 'DENBOX AI' 'completely remove' 'uninstall-1'; $null = [Win]::Press($window, 'Yes')
  Get-Window 'Uninstall' 'downloaded models' 'uninstall-2'   # our own questions carry the title that Inno Setup gives them
  [Windows.Forms.SendKeys]::SendWait('{ENTER}')   # whoever only presses Enter keeps the chats
  Get-Window 'DENBOX AI' 'successfully' 'uninstall-3'; $null = [Win]::Press($window, 'OK')
  Is (Wait-For { !(Test-Path $app) } 30) 'the app is gone' "$(Get-ChildItem $app -Recurse -Name -ErrorAction SilentlyContinue)"
  Is ($had -and (Draft) -eq $had) 'the chats stay' (Draft)
  Is (!(Test-Path $entry)) 'the entry in the Start menu is gone'
  Is (!(Test-Path $ours)) 'so is the entry that lets Chrome start our program'
  Is (Test-Path $theirs_) 'and that of another copy stays'
}
Step 'the ZIP, in a folder with spaces and umlauts' {
  Need-Chats; $had = Draft; $zip = "$folder\Für Zuhause ä ö ü 模型"
  Measure-It 'unpacking the ZIP' { $null = Invoke-AsThem "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" "-NoProfile -Command `"Expand-Archive -LiteralPath '$packed' -DestinationPath '$zip'`"" 10 }
  Is (Test-Path "$zip\DENBOX AI\DENBOX AI.exe") 'Windows itself unpacks it'
  Compare-List "$zip\DENBOX AI" 'unpacked'
  Is ((Get-FileHash "$zip\DENBOX AI\TERMS.txt").Hash -eq (Get-FileHash "$PSScriptRoot\TERMS.txt").Hash) 'with the same terms as the installer' "$zip\DENBOX AI\TERMS.txt"
  $before = Starts
  $null = Start-AsThem "$zip\DENBOX AI\DENBOX AI.exe"
  Wait-Open $before 'the ZIP'
  Is ($had -and (Draft) -eq $had) 'with the same chats' (Draft)
  Close-It 'the ZIP'
  Compare-List "$zip\DENBOX AI" 'after it was used'
}
Step 'everything is to go, while the app is open' {
  Install $setup 'the new version installs without questions'
  # A made-up key and the three protected places, as after connecting a server, using a model, the built-in engine and reading a file.
  $said = Invoke-AsThem "$app\runtime\python.exe" "-I -B -X utf8 -c `"import sys; sys.path.insert(0, r'$app\service'); import cloud, container, files, guard, servers; k = next(iter(servers.shared()['KINDS'])); servers.keys().put(servers.account(k), 'made up'); servers.keys().put(cloud.ACCOUNT, 'made up'); print(servers.keys().get(servers.account(k)), *(container.Container(n).folder for n in (*guard.BOXES, files.NAME)), sep='|')`"" 2
  $key, $places = $said -split '\|' -replace '\\AC$', ''
  Is ($key -eq 'made up' -and @($places).Count -eq 3 -and !((Test-Path $places) -eq $false)) 'there is a key, two places for models and one for files' $said
  $before = Starts
  $null = Start-AsThem "$app\DENBOX AI.exe"; Wait-Open $before 'the app that is open while it is uninstalled'
  $null = Invoke-AsThem $uninstall '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /data=delete' 3
  Is (Wait-For { !(Test-Path $app) -and !(Test-Path $data) } 60) 'app and chats are gone' "$($theirs.ExitCode) $(Get-ChildItem $data -Name -ErrorAction SilentlyContinue)"
  Is (@($places).Count -eq 3 -and !((Test-Path $places) -eq $true)) 'so are the three places' ($places -join ', ')
  $said = Invoke-AsThem "$place\older\runtime\python.exe" "-I -B -X utf8 -c `"import sys; sys.path.insert(0, r'$place\older\service'); import cloud, servers; print([servers.keys().get(a) for a in [*(servers.account(k) for k in servers.shared()['KINDS']), cloud.ACCOUNT]])`"" 2
  Is ($said -match '^\[None(, None)*\]$') 'and the key' $said
}
Step 'everything is to go, but the chats are in another place' {
  Need-App
  if (Test-Path $data) { Remove-Item $data -Recurse -Force }
  $far = "$folder\große Platte"; New-Item $far, $data -ItemType Directory -Force | Out-Null; 'made up' | Set-Content "$far\history.db"
  New-Item "$data\data" -ItemType Junction -Value $far | Out-Null
  $null = Start-AsThem $uninstall '/VERYSILENT /NORESTART /data=delete'
  Get-Window 'Uninstall' 'are still here' 'uninstall-elsewhere' 60
  Is ([Win]::Says($window).Contains($far)) 'and it names the place' ''; $null = [Win]::Press($window, 'OK')
  Is (Wait-For { !(Test-Path $app) -and !(Test-Path $data) } 30) 'the app and the link are gone' ''
  Is (Test-Path "$far\history.db") 'the chats are where the message says' $far
}
Step 'from the published version before, and back' {
  if (!$Earlier) { Write-Host '  NOT TRIED: no published installer was named'; return }
  Copy-Item $Earlier $place; $published = "$place\$(Split-Path $Earlier -Leaf)"
  if (Test-Path $uninstall) { $null = Invoke-AsThem $uninstall '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART' 3 }
  if (Test-Path $data) { Remove-Item $data -Recurse -Force }
  Install $published 'the published version installs'
  Is (!(Test-Path "$app\builtin")) 'it has no built-in engine' ''
  $before = Starts; $null = Start-AsThem "$app\DENBOX AI.exe"; Wait-Open $before 'the published version'
  Front 'DENBOX AI'; Start-Sleep 1; [Windows.Forms.SendKeys]::SendWait('Typed with the published version'); Start-Sleep 1; Close-It 'the published version'
  $had = Draft; Is ($had.Contains('Typed with the published version')) 'the typed text is kept' $had
  Install $setup 'this version over the published one'
  Compare-List $app 'this version over the published one'
  $before = Starts; $null = Start-AsThem "$app\DENBOX AI.exe"; Wait-Open $before 'this version after the published one'; Is ((Draft) -eq $had) 'with the same text' (Draft); Close-It 'this version after the published one'
  $model = Get-Item "$app\builtin\*.gguf" | Select-Object -First 1; $which = { (fsutil file queryfileid $model.FullName) -replace '.*(0x\w+).*', '$1' }; $id = & $which
  Install $published 'back to the published version'
  $said = @(& $py -X utf8 -B "$root\tools\package.py" verify $app); Is (!($said -notlike 'not on the list: builtin/*')) 'its own files are whole' ($said -join '; ')
  $before = Starts; $null = Start-AsThem "$app\DENBOX AI.exe"; Wait-Open $before 'the published version again'; Is ((Draft) -eq $had) 'with the same text as before' (Draft); Close-It 'the published version again'
  Write-Host "  info  the published installer does not know the built-in engine: $((Get-ChildItem "$app\builtin" -File | Measure-Object Length -Sum).Sum) bytes of it stay beside it"
  Install $setup 'forward again'
  Is ((& $which) -eq $id) 'the model that stayed is not written again' $id
  Compare-List $app 'forward again'
  Install $published 'back once more, to uninstall from there'
  Measure-It 'uninstalling' { $null = Invoke-AsThem $uninstall '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART' 3 }
  Is (Wait-For { !(Test-Path $app) } 60) 'the published uninstaller leaves nothing of either' "$(Get-ChildItem $app -Recurse -Name -ErrorAction SilentlyContinue)"
  Is ((Draft) -eq $had) 'and the chats stay' (Draft)
}
Step 'the installer once more' {   # only for information: from another folder and with other times. What is published was made in a run of its own, so it matters whether that gives the same file
  robocopy "$root\out\app" "$place\same" /E /NFL /NDL /NJH /NJS /NP | Out-Null
  Get-ChildItem "$place\same" -Recurse -File | ForEach-Object { $_.LastWriteTime = (Get-Date).AddDays(-3) }
  & "$root\out\inno\ISCC.exe" /Qp "/DVersion=$version" "/DBuiltin=$root\out\builtin.iss" @(if (Test-Path "$dist\*-Setup-1.bin") { '/DSlice=1900000000' }) "/DOutName=$((Get-Item "$dist\*-Setup.exe").BaseName)" "/DApp=$place\same" "/DOut=$place\again" "$PSScriptRoot\DENBOX.iss"; Is (!$LASTEXITCODE) 'it can be made again' "exit code $LASTEXITCODE"
  $both = Get-FileHash "$dist\*Setup.exe", "$place\again\*Setup.exe" -Algorithm SHA256
  Write-Host "  info  the installer made a second time is $(if (@($both.Hash | Sort-Object -Unique).Count -eq 1) { 'the same file' } else { "ANOTHER file: $($both.Hash -join ', ')" })"
}
}
catch { $script:all++; Write-Host "  FAIL  the check ran to its end  $_ $($_.InvocationInfo.PositionMessage)"; Say-It '| the check itself | RED: it did not run to its end | |' }
finally {
  Copy-Item "$place\logs\*" $seen -ErrorAction SilentlyContinue
  if ($data -and (Test-Path "$data\host.log")) { Copy-Item "$data\host.log" $seen }
  $script:bad = $false; Remove-Them; if ($bad) { $script:all++ }
}
Write-Host "`nall together: $([math]::Round($clock.Elapsed.TotalMinutes, 1)) minutes"
if ($all) { Write-Host "$all part(s) are red"; exit 1 }
Write-Host 'All checks passed'
exit 0
