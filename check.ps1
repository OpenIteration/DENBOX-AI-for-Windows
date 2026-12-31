# Builds everything, runs all checks, then uses the real app: start, type, picture, close, start again, kill.
# A failure in one step does not stop the others, but the whole check fails at the end. Evidence goes to out\evidence. The app runs with a test folder, never with your own data.
# -Part tests runs the Python tests only, and -Share 1/2 of them the first half; -Part app all the rest. GitHub does these at the same time on three machines (check.yml). Without them, all of it runs here.
param([ValidateSet('all', 'tests', 'app')]$Part = 'all', [ValidatePattern('^\d+/\d+$')]$Share = '1/1')
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
Remove-Item out\evidence, out\data -Recurse -Force -ErrorAction SilentlyContinue
New-Item out\evidence -ItemType Directory -Force | Out-Null
Start-Transcript out\evidence\check.txt | Out-Null
try { & .\build.ps1 -Test }
finally {
  if (Test-Path out\files.txt) { Copy-Item out\files.txt out\evidence }
  if (Test-Path out\app\runtime\LICENSE.txt) { Copy-Item out\app\runtime\LICENSE.txt out\evidence\python-licence.txt }
  if (Test-Path out\app\licences) { Copy-Item out\app\licences out\evidence\licences -Recurse }   # to read what the packages brought
}
$script:bad = 0; $script:app = $null
function Is($ok, $name, $got) { if ($ok) { Write-Host "  ok    $name  $got" } else { Write-Host "  FAIL  $name  $got"; $script:bad++ } }
function Wait-For($what, $seconds = 15) { for ($i = 0; $i -lt $seconds * 10; $i++) { if (& $what) { return $true }; Start-Sleep -Milliseconds 100 }; return $false }

# Whether the app is still made of the same files: names, sizes and times. After each step, so that the one to blame is named, and only that one.
function Files { Get-ChildItem "$PSScriptRoot\out\app" -Recurse -File -Force | ForEach-Object { "$($_.FullName) $($_.Length) $($_.LastWriteTimeUtc.Ticks)" } }
function Test-Same($what) {
  $now = @(Files); $new = Compare-Object $built $now
  if ($new -or !$now) { Is $false "$what left the folder of the app as it was" ($new.InputObject -join '; ') }
  $script:built = $now
}

# One step after the other. What a broken step leaves running is stopped, so that it cannot disturb the next one.
function Step($name, $what) {
  Write-Host $name
  $before = $bad
  try { . $what } catch { Is $false "$name ran to its end" "$_ $($_.InvocationInfo.PositionMessage)" }
  if ($bad -gt $before -and $app -and !$app.HasExited) { try { Picture "failure in $name" } catch { Write-Host "  info  no picture: $_" } }
  Ours | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
  Test-Same $name
}

$py = Resolve-Path out\app\runtime\python.exe
if ($Part -ne 'tests') {
Write-Host 'the parts and their licences'
& $py -X utf8 -B tools\parts.py out\app out\files.txt; if ($LASTEXITCODE) { $bad++ }
& $py -X utf8 -B parity\check.py; if ($LASTEXITCODE) { $bad++ }
}
$script:built = @(Files)
if ($Part -ne 'app') {
& $py -X utf8 -B tools\tests.py 4 $Share; if ($LASTEXITCODE) { $bad++ }   # side by side, and those that make a container by themselves at the end
Test-Same 'the Python tests'
}
if ($Part -eq 'tests') {
  Stop-Transcript | Out-Null
  if ($bad) { Write-Host "$bad part(s) failed"; exit 1 }
  Write-Host "All checks of share $Share passed"; exit 0
}
foreach ($file in Get-Item *.ps1, tools\*.ps1, engines\*.ps1, installer\*.ps1) {   # those in engines and installer run seldom and long, so they are at least read here
  $wrong = $null; $null = [Management.Automation.Language.Parser]::ParseFile($file.FullName, [ref]$null, [ref]$wrong)
  Is (!$wrong) "$($file.Name) can be read by PowerShell" ($wrong -join '; ')
}

# The real app comes before the other window tests, so the first start is the first use of WebView2 on this machine.
$env:DENBOX_DATA = Join-Path $PSScriptRoot 'out\data'
$exe = Resolve-Path 'out\app\DENBOX AI.exe'; $log = Join-Path $env:DENBOX_DATA 'host.log'
$typed = 'Typed by a test with real key events'
# Everything that belongs to this copy: programs from its folder, and WebView2 programs that use its data folder.
function Ours { @(Get-CimInstance Win32_Process | Where-Object { $_.ProcessId -ne $PID -and ("$($_.ExecutablePath)".StartsWith("$PSScriptRoot\out\app\") -or "$($_.CommandLine)".Contains("$($env:DENBOX_DATA)\webview")) }) }
function Start-App {
  $script:lines = if (Test-Path $log) { @(Get-Content $log).Count } else { 0 }
  $clock = [Diagnostics.Stopwatch]::StartNew()
  $script:app = Start-Process $exe -PassThru; $null = $app.Handle   # keeps the exit code readable
  $ok = Wait-For { (Test-Path $log) -and (@(Get-Content $log) | Select-Object -Skip $lines) -match 'page has the chats' } 60
  Is $ok 'the page has the chats' "$($clock.ElapsedMilliseconds) ms after the start"
  "$($clock.ElapsedMilliseconds) ms" | Add-Content out\evidence\start-times.txt
}
Add-Type -AssemblyName System.Drawing, System.Windows.Forms, Microsoft.VisualBasic
Add-Type 'using System; using System.Runtime.InteropServices; public static class Win {
  public struct Box { public int L, T, R, B; }
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out Box b);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int how);
  [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr h);
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow(); }'
function Picture($name) {
  $app.Refresh(); $b = New-Object Win+Box
  if (!$app.MainWindowHandle -or ![Win]::GetWindowRect($app.MainWindowHandle, [ref]$b)) { return Is $false "picture $name" 'no window' }
  $image = New-Object Drawing.Bitmap ($b.R - $b.L), ($b.B - $b.T)
  $g = [Drawing.Graphics]::FromImage($image); $g.CopyFromScreen($b.L, $b.T, 0, 0, $image.Size); $g.Dispose()
  $image.Save((Join-Path $PSScriptRoot "out\evidence\$name.png")); $image.Dispose()
}
# First the counting itself: a failed point and a broken step must both count, or the end of this file would prove nothing.
Step 'a made-up failure, to test the count' { Is $false 'made up'; throw 'made up' }
if ($bad -lt 2) { throw 'Failures are not counted' }
$bad -= 2
# The checks of the app never go online. DENBOX_NO_NET makes the app refuse it by itself. Should that fail one day, the firewall holds the app's Python back,
# but only on GitHub's own machine, as below. Only the step that looks at the network itself takes the rule away for a moment.
$env:DENBOX_NO_NET = '1'
$github = $env:GITHUB_ACTIONS -eq 'true' -and $env:RUNNER_ENVIRONMENT -eq 'github-hosted'
# What one try says: 'online' when either site answers, otherwise the reasons.
$code = @'
import urllib.request
said = []
for site in ('https://www.microsoft.com', 'https://github.com'):
    try:
        urllib.request.urlopen(site, timeout=10).close()
        said = ['online']
        break
    except Exception as e: said.append(f'{site}: {type(e).__name__} {e}')
print('; '.join(said))
'@
$try = { $code | & $py -B - }
function Hold-Back {
  Set-NetFirewallProfile -All -Enabled True
  $null = New-NetFirewallRule -DisplayName 'DENBOX no net' -Direction Outbound -Action Block -Program "$py"
}
try {
if ($github) { Step 'the app cannot go online during these checks' {
  Hold-Back
  $said = & $try
  Is ($said -match '10013' -and $said -notmatch 'online') 'its Python reaches no site' $said
} }
Step 'the real app' {
  Start-App
  $app.Refresh(); Is ($app.MainWindowTitle -eq 'DENBOX AI') 'has its window' $app.MainWindowTitle
  try { [Microsoft.VisualBasic.Interaction]::AppActivate($app.Id) } catch { }
  Start-Sleep 1
  Is ([Win]::GetForegroundWindow() -eq $app.MainWindowHandle) 'is in front'
  [Windows.Forms.SendKeys]::SendWait($typed)
  Start-Sleep 1
  Picture 'window'
  [Windows.Forms.SendKeys]::SendWait('{ENTER}')   # there is no model, so the question waits in its chat
  Start-Sleep 1
  Picture 'sent'
  Write-Host "  info  $((Ours).Count) processes, $([int]((Ours | Measure-Object WorkingSetSize -Sum).Sum / 1MB)) MB together"
  $script:webview = (Ours | Where-Object Name -eq 'msedgewebview2.exe' | Select-Object -First 1).ExecutablePath
  $far = @(Get-NetTCPConnection -State Established -ErrorAction SilentlyContinue | Where-Object { $_.OwningProcess -in (Ours).ProcessId -and $_.RemoteAddress -notin '127.0.0.1', '::1' })
  Write-Host "  info  connections to other computers during an ordinary start: $($far.Count) $(($far.RemoteAddress | Sort-Object -Unique) -join ', ')"
  $null = $app.CloseMainWindow()
  Is ($app.WaitForExit(15000) -and $app.ExitCode -eq 0) 'closes in order' $app.ExitCode
  Is (Wait-For { !(Ours) }) 'leaves no process' ((Ours).Name -join ', ')
  $changed = Compare-Object $built @(Files)
  Is (!$changed) 'a normal start changes nothing in the folder of the app' ($changed.InputObject -join '; ')
  $kept = & $py -X utf8 -B -c "import sqlite3,sys; print(sqlite3.connect(sys.argv[1]+'/data/history.db').execute('select waiting from rooms').fetchall())" $env:DENBOX_DATA
  Is ("$kept".Contains($typed)) 'the question waits in the database' $kept
  Is (!(Test-Path "$($env:DENBOX_DATA)\data\models")) 'and no model was downloaded for it'

  Start-App
  Start-Sleep 1
  Picture 'second-start'
  $null = [Win]::ShowWindow($app.MainWindowHandle, 6)   # minimized
  $again = Start-Process $exe -PassThru; $null = $again.Handle
  Is ($again.WaitForExit(15000) -and $again.ExitCode -eq 0) 'a second start ends' $again.ExitCode
  Is (Wait-For { [Win]::GetForegroundWindow() -eq $app.MainWindowHandle -and ![Win]::IsIconic($app.MainWindowHandle) }) 'and brings the first window to the front'
  Is (@(Ours | Where-Object Name -eq 'DENBOX AI.exe').Count -eq 1) 'there is one copy'
  $null = $app.CloseMainWindow()
  Start-App   # at once, while the copy before may still be saving
  Is (Wait-For { @(Ours | Where-Object Name -eq 'DENBOX AI.exe').Count -eq 1 }) 'a start right after closing waits for the old copy'
  Stop-Process -Id $app.Id -Force
  Is (Wait-For { !(Ours) }) 'killed: leaves no process' ((Ours).Name -join ', ')
}
Step 'the model engine' {
  if (Test-Path out\app\engine) {
    $said = & out\app\engine\llama-server.exe --version 2>&1 | Out-String
    Is ($said -match 'version: 1\.2\.0 \(build 13368, commit 7b923e60a\)') 'starts from the folder of the app and names its version' ($said -replace '\s+', ' ')
  } else { Write-Host '  NOT CHECKED: the engine was not in the cache, so the app was built without it' }
}
Step 'the host' { & out\checks\Checks.exe out\app contracts\cases.json; if ($LASTEXITCODE) { $script:bad++ } }
# Only on GitHub's own machine, which is thrown away afterwards, and not on a runner of somebody else: a check must not change the
# registry, the firewall or the users of a real PC.
if (!$github) { Write-Host 'NOT CHECKED on this PC: without WebView2, which C++ runtime is used, without a network, a second Windows user' }
else { Step 'without WebView2, then with it' {
  # Apps find WebView2 through these keys, which its installer writes. Without them it is not installed; with them again, it is.
  $id = '{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}'
  $keys = @(foreach ($root in 'HKLM:\SOFTWARE\WOW6432Node', 'HKLM:\SOFTWARE', 'HKCU:\Software') { foreach ($k in 'Clients', 'ClientState') { "$root\Microsoft\EdgeUpdate\$k\$id" } }) | Where-Object { Test-Path $_ }
  Write-Host "  info  $($keys -join '; ')"
  try {
    foreach ($k in $keys) { Rename-Item $k "$id away" }
    $script:app = Start-Process $exe -PassThru; $null = $app.Handle
    Is (Wait-For { $app.Refresh(); $app.MainWindowHandle -ne 0 -and (Get-Content $log)[-1] -match 'WebView2 missing' }) 'says that it is missing' (Get-Content $log)[-1]
    try { [Microsoft.VisualBasic.Interaction]::AppActivate($app.Id) } catch { }
    Start-Sleep 1
    Picture 'no-webview2'
  }
  finally { foreach ($k in $keys) { if (Test-Path "$k away") { Rename-Item "$k away" $id } } }
  $script:lines = @(Get-Content $log).Count
  [Windows.Forms.SendKeys]::SendWait('{ENTER}')
  Is (Wait-For { (@(Get-Content $log) | Select-Object -Skip $lines) -match 'page has the chats' } 60) 'opens after Try again' (Get-Content $log)[-1]
  $app.Refresh(); $null = $app.CloseMainWindow()
  Is ($app.WaitForExit(15000) -and $app.ExitCode -eq 0) 'closes in order' $app.ExitCode
}
Step 'the C++ runtime is that of Windows' {   # the app does not come with it; without it, host\Checks.cs shows the message that names Microsoft's page
  $brought = @(Get-ChildItem out\app -Recurse -File -Force | Where-Object Name -match '^(vcruntime|msvcp|concrt|vccorlib|vcomp|vcamp|vc_redist).*\.(dll|exe)$')
  Is (!$brought) 'the app brings none of its files' ($brought.Name -join ', ')
  Start-App
  $line = @(Get-Content $log | Select-Object -Skip $lines) -match 'Visual C\+\+ runtime' | Select-Object -First 1
  Is ($line -match 'runtime in Windows, 14\.') 'the host finds the one of Windows' $line
  $used = @(Ours | Where-Object Name -eq 'python.exe' | ForEach-Object { (Get-Process -Id $_.ProcessId).Modules.FileName }) -match 'vcruntime140' | Sort-Object -Unique
  Is ($used -and !($used -notlike "$env:SystemRoot\System32\*")) 'and Python uses it' ($used -join ', ')
  $null = $app.CloseMainWindow()
  Is ($app.WaitForExit(15000) -and $app.ExitCode -eq 0) 'closes in order' $app.ExitCode
}
Step 'without a network, as a new person' {
  Remove-NetFirewallRule -DisplayName 'DENBOX no net'
  # A network that should be there gets five tries.
  $online = { foreach ($n in 1..5) { $said = & $try; if ($said -eq 'online') { break }; Write-Host "  info  try $n $said"; Start-Sleep 5 }; $said }
  $said = & $online
  Is ($said -eq 'online') 'there is a network before' $said
  Set-NetFirewallProfile -All -Enabled True
  foreach ($program in "$exe", "$py", $script:webview) { $null = New-NetFirewallRule -DisplayName 'DENBOX check' -Direction Outbound -Action Block -Program $program }
  $said = & $try
  Is ($said -and $said -ne 'online') 'the firewall keeps the programs of the app off the network' $said
  $env:DENBOX_DATA = Join-Path $PSScriptRoot 'out\data-offline'; $log = Join-Path $env:DENBOX_DATA 'host.log'
  Remove-Item $env:DENBOX_DATA -Recurse -Force -ErrorAction SilentlyContinue
  Start-App
  $far = @(Get-NetTCPConnection -State Established -ErrorAction SilentlyContinue | Where-Object { $_.OwningProcess -in (Ours).ProcessId -and $_.RemoteAddress -notin '127.0.0.1', '::1' })
  Is (!$far) 'no connection leaves this PC' ($far.RemoteAddress -join ', ')
  Start-Sleep 1
  Picture 'offline'
  $null = $app.CloseMainWindow()
  Is ($app.WaitForExit(15000) -and $app.ExitCode -eq 0) 'closes in order' $app.ExitCode
  Remove-NetFirewallRule -DisplayName 'DENBOX check'
  $said = & $online
  Is ($said -eq 'online') 'without these rules the network is there again' $said   # so it was the rules that kept them off
}
Remove-NetFirewallRule -DisplayName 'DENBOX check' -ErrorAction SilentlyContinue
Hold-Back
Step 'a second Windows user' {
  $env:DENBOX_DATA = Join-Path $PSScriptRoot 'out\data'   # the first user's, with the typed text in it
  $user = 'denbox-check'
  # The password is in memory only. The user is an ordinary one, no administrator.
  $password = ConvertTo-SecureString ('aA1!' + [Security.Cryptography.RandomNumberGenerator]::GetHexString(32)) -AsPlainText -Force
  function Start-AsThem($file, $arguments, $read) {
    $i = [Diagnostics.ProcessStartInfo]::new("$file", $arguments)
    $i.UserName = $user; $i.Domain = $env:COMPUTERNAME; $i.Password = $password; $i.LoadUserProfile = $true
    $i.UseShellExecute = $false; $i.WorkingDirectory = $env:SystemRoot; $i.RedirectStandardError = $read
    return [Diagnostics.Process]::Start($i)
  }
  function Read-AsThem($file) { $p = Start-AsThem $py "-I -B -c `"open(r'$file','rb')`"" $true; $said = $p.StandardError.ReadToEnd(); $p.WaitForExit(); return "$($p.ExitCode) $(($said.Trim() -split '\n')[-1])" }
  try {
    $sid = (New-LocalUser $user -Password $password -Description 'Removed again by check.ps1').SID.Value
    Add-LocalGroupMember -SID 'S-1-5-32-545' -Member $user -ErrorAction SilentlyContinue
    icacls "$PSScriptRoot\out\app" /grant "*${sid}:(OI)(CI)RX" /Q | Out-Null
    $mine = "$($env:DENBOX_DATA)\data\history.db"; $copy = "$($env:DENBOX_DATA)\data\history.spare.db"
    icacls (Split-Path $mine) /grant '*S-1-5-32-545:(OI)(CI)RX' /Q | Out-Null   # as if somebody had opened the folder to all users
    Is ((Read-AsThem $mine) -eq '0 ' -and (Read-AsThem $copy) -eq '0 ') 'can open the chats and their copy while the folder is open to all'
    Start-App   # closes it again
    $said = Read-AsThem "$PSScriptRoot\out\app\LICENSE"
    Is ($said -eq '0 ') 'can open the files of the app' $said
    $said = Read-AsThem $mine
    Is ((Test-Path $mine) -and $said -match '^1 PermissionError') 'cannot open the chats of the first user' $said
    $said = Read-AsThem $copy
    Is ((Test-Path $copy) -and $said -match '^1 PermissionError') 'nor their copy' $said
    $theirs = Start-AsThem $exe '' $false
    $folder = (Get-CimInstance Win32_UserProfile | Where-Object SID -eq $sid).LocalPath
    $their = "$folder\AppData\Local\DENBOX AI"
    Is (Wait-For { (Test-Path "$their\host.log") -and (Get-Content "$their\host.log") -match 'page has the chats' } 90) 'gets a window and a folder of their own' $their
    Is (!$app.HasExited -and !$theirs.HasExited) 'both users work at the same time'
    $who = (Get-Acl "$their\data").Access.IdentityReference | ForEach-Object { $_.Translate([Security.Principal.SecurityIdentifier]).Value } | Sort-Object -Unique
    Is (($who -join ' ') -eq (@($sid, 'S-1-5-18', 'S-1-5-32-544') | Sort-Object) -join ' ') 'their folder is open to them, Windows and administrators only' ($who -join ' ')
    Start-Sleep 1
    & { $app = $theirs; Picture 'second-user' }
    $theirs.Refresh(); $null = $theirs.CloseMainWindow()
    Is ($theirs.WaitForExit(15000) -and $theirs.ExitCode -eq 0) 'closes in order' $theirs.ExitCode
    $kept = & $py -X utf8 -B -c "import sqlite3,sys; print(sqlite3.connect(sys.argv[1]).execute('select count(*), max(draft) from rooms').fetchall())" "$their\data\history.db"
    Is ("$kept" -match '^\[\(1, ' -and !"$kept".Contains($typed)) 'their chats are their own' $kept
  }
  finally {
    if ($theirs -and !$theirs.HasExited) { Stop-Process -Id $theirs.Id -Force }
    $gone = Wait-For {   # their profile is let go a moment after their last program
      if ($sid) { Get-CimInstance Win32_UserProfile | Where-Object SID -eq $sid | Remove-CimInstance -ErrorAction SilentlyContinue }
      Get-LocalUser $user -ErrorAction SilentlyContinue | Remove-LocalUser -ErrorAction SilentlyContinue
      !(Get-LocalUser $user -ErrorAction SilentlyContinue) -and !($folder -and (Test-Path $folder))
    } 30
    Is $gone 'the test user is removed again, with all their files'
  }
} }
Step 'the same files in the end' {
  $null = & $py -X utf8 -B tools\parts.py out\app out\used.txt
  $changed = Compare-Object (Get-Content out\files.txt) (Get-Content out\used.txt)
  Is (!$changed) 'after every start in this check, the app is still made of the same files' ($changed.InputObject -join '; ')
}
Step 'the build' {   # last, because it points this window to other copies of .NET
  . .\tools\parts.ps1
  $cache = "$PSScriptRoot\out\cache"; $wrong = "$PSScriptRoot\out\wrong"
  Remove-Item $wrong -Recurse -Force -ErrorAction SilentlyContinue
  New-Item $wrong -ItemType Directory -Force | Out-Null
  $file = Copy-Item (Get-Part 'Python' $cache) $wrong -PassThru   # one part is enough: every part goes the same way
  $s = [IO.File]::Open($file.FullName, 'Open', 'ReadWrite'); $s.Position = [long]($s.Length / 2); $b = $s.ReadByte(); $s.Position--; $s.WriteByte($b -bxor 1); $s.Dispose()
  $said = try { Get-Part 'Python' $wrong; 'taken' } catch { "$_" }
  Is ($said -match 'not the expected file' -and !(Test-Path $file)) 'Python with one changed bit is refused' $said
  # The same sources in another folder must give the same files. That copy is then used to restore the packages.
  $second = Join-Path ([IO.Path]::GetTempPath()) 'denbox second build'
  Remove-Item $second -Recurse -Force -ErrorAction SilentlyContinue
  robocopy . $second /E /XD out bin obj .git /NFL /NDL /NJH /NJS /NP | Out-Null
  & "$second\build.ps1" -Cache $cache -Engine "$PSScriptRoot\out\engine" -Test
  Set-Location $PSScriptRoot
  $other = Compare-Object (Get-Content out\files.txt) (Get-Content "$second\out\files.txt")
  Is (!$other) 'a second build in another folder gives the same files' ($other.InputObject -join '; ')
  # A package that is not in the folder of checked ones is not fetched from anywhere else.
  foreach ($feed in 'all', 'one missing') {
    Copy-Item $cache\packages "$wrong\$feed" -Recurse
    if ($feed -ne 'all') { Remove-Item "$wrong\$feed\system.memory.*" }
    $env:NUGET_PACKAGES = "$wrong\$feed unpacked"
    $said = & "$env:DOTNET_ROOT\dotnet.exe" restore "$second\host\DenboxAI.csproj" --force --source "$wrong\$feed" -v q 2>&1 | Out-String
    Is (($LASTEXITCODE -eq 0) -eq ($feed -eq 'all')) "the packages from a folder, $feed" ([regex]::Match($said, 'NU\d+').Value)
  }
  Remove-Item $second, $wrong -Recurse -Force -ErrorAction SilentlyContinue
}
}
finally {
  if ($github) { Remove-NetFirewallRule -DisplayName 'DENBOX no net' -ErrorAction SilentlyContinue }
  if (Test-Path $log) { Copy-Item $log out\evidence\host.log }
  Stop-Transcript | Out-Null
}
# An exit code of its own: the last program above was meant to fail, and its code would stay behind.
if ($bad) { Write-Host "$bad part(s) failed"; exit 1 }
Write-Host 'All checks passed'
exit 0
