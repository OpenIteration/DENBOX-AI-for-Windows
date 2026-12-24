# For run.ps1 and build.ps1: checked downloads, and an ordinary Windows user whose programs cannot reach the network.
# Only on GitHub's own machine, which is thrown away afterwards.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
if ($env:GITHUB_ACTIONS -ne 'true' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted') { throw 'This makes a Windows user and firewall rules, so it runs only on a machine of GitHub.' }
$py = (& python -c 'import sys; print(sys.executable)').Trim()
$user = 'denbox-engines'; $bad = $false; $sid = $null
$password = ConvertTo-SecureString ('aA1!' + [Security.Cryptography.RandomNumberGenerator]::GetHexString(32)) -AsPlainText -Force   # in memory only

# Each file must have the size and the hash that were written down before.
function Get-Checked($downloads, $to) {
  foreach ($d in $downloads) {
    $file = Join-Path $to $d.file
    curl.exe --fail --location --silent --show-error --proto '=https' --proto-redir '=https' --retry 3 --max-filesize $d.size --output $file $d.url
    if ($LASTEXITCODE) { throw "$($d.name) could not be downloaded" }
    $hash = (Get-FileHash $file -Algorithm SHA256).Hash
    if ($hash -ne $d.sha256 -or (Get-Item $file).Length -ne $d.size) { Remove-Item $file; throw "$($d.name) is not the expected file: $hash" }
    Write-Host "  ok    $($d.name) $($d.version) has the expected hash"
  }
}
function New-Them { $script:sid = (New-LocalUser $user -Password $password -Description 'Removed again by engines\ordinary.ps1').SID.Value; Add-LocalGroupMember -SID 'S-1-5-32-545' -Member $user -ErrorAction SilentlyContinue }
function Grant-Them($folder, $right) { icacls $folder /grant "*${sid}:(OI)(CI)$right" /Q | Out-Null; if ($LASTEXITCODE) { throw "No rights to $folder" } }
# Runs a program as this user and gives back what it says; its exit code is in $theirs. With $variables, it sees those and no others.
function Invoke-AsThem($program, $arguments, $minutes, $variables) {
  $i = [Diagnostics.ProcessStartInfo]::new($program, $arguments)
  $i.UserName = $user; $i.Domain = $env:COMPUTERNAME; $i.Password = $password; $i.LoadUserProfile = $true
  $i.UseShellExecute = $false; $i.CreateNoWindow = $true; $i.WorkingDirectory = $env:SystemRoot; $i.RedirectStandardOutput = $i.RedirectStandardError = $true
  $i.StandardOutputEncoding = $i.StandardErrorEncoding = [Text.Encoding]::UTF8
  if ($variables) { $i.Environment.Clear(); foreach ($v in $variables.GetEnumerator()) { $i.Environment[$v.Key] = $v.Value } }
  $script:theirs = [Diagnostics.Process]::Start($i)
  $out = $theirs.StandardOutput.ReadToEndAsync(); $errors = $theirs.StandardError.ReadToEndAsync()
  if (!$theirs.WaitForExit($minutes * 60000)) { $theirs.Kill($true); Write-Host "  FAIL  stopped after $minutes minutes"; $script:bad = $true }
  if ($errors.Result) { Write-Host $errors.Result }
  return $out.Result.Trim()
}
function Test-Network($want, $name) {
  foreach ($n in 1..5) {
    $said = Invoke-AsThem $py "-I `"$PSScriptRoot\measure.py`" online ." 2
    if (($said -eq 'online') -eq $want -and $said) { Write-Host "  ok    $name  $said"; return }
    if (!$want) { break }   # a network that should be blocked gets no second try
    Start-Sleep 5
  }
  Write-Host "  FAIL  $name  $said"; $script:bad = $true
}
function Block-Network($programs) {
  Set-NetFirewallProfile -All -Enabled True
  foreach ($program in $programs) { $null = New-NetFirewallRule -DisplayName 'DENBOX engines' -Direction Outbound -Action Block -Program $program }
  $null = New-NetFirewallRule -DisplayName 'DENBOX engines' -Direction Outbound -Action Block -LocalUser "D:(A;;CC;;;$sid)"   # and everything else this user starts
}
function Remove-Them {
  Remove-NetFirewallRule -DisplayName 'DENBOX engines' -ErrorAction SilentlyContinue
  if (!$sid) { return }
  Get-Process -IncludeUserName -ErrorAction SilentlyContinue | Where-Object UserName -eq "$env:COMPUTERNAME\$user" | Stop-Process -Force -ErrorAction SilentlyContinue
  foreach ($n in 1..30) {   # Windows lets go of a profile a moment after its last program
    Get-CimInstance Win32_UserProfile | Where-Object SID -eq $sid | Remove-CimInstance -ErrorAction SilentlyContinue
    if (!(Get-CimInstance Win32_UserProfile | Where-Object SID -eq $sid)) { break }
    Start-Sleep 1
  }
  Remove-LocalUser $user -ErrorAction SilentlyContinue
  $gone = !(Get-LocalUser $user -ErrorAction SilentlyContinue) -and !(Get-CimInstance Win32_UserProfile | Where-Object SID -eq $sid)
  Write-Host "  $(if ($gone) { 'ok  ' } else { 'FAIL' })  the user is removed again"
  if (!$gone) { $script:bad = $true }
}
