# Runs single tests again and again in the app as it is built, and says what lay behind each failure (tests\again.py). It touches nothing but its own temporary folders.
param([int]$Times = 200, [string[]]$Names = @('test_backup.Restore.test_a_day_that_is_none', 'test_backup.Stopped*20', 'test_rest.Rest.test_an_earlier_batch_after_a_restart', 'test_gamewin.Program.test_a_game_waits_for_no_chat*400'))
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
& "$root\build.ps1"
# Who else opens files here: the virus scanner of Windows and its search.
try { Get-MpComputerStatus | Format-List AMRunningMode, RealTimeProtectionEnabled, OnAccessProtectionEnabled | Out-String | Write-Host } catch { Write-Host 'Nothing is known of a virus scanner' }
Get-Service WSearch, WinDefend -ErrorAction SilentlyContinue | Format-Table Name, Status -AutoSize | Out-String | Write-Host
& "$root\out\app\runtime\python.exe" -X utf8 -B "$root\tests\again.py" $Times @Names
exit $LASTEXITCODE
