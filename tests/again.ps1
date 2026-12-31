# Runs single tests again and again in the app as it is built, and says what lay behind each failure (tests\again.py). It touches nothing but its own temporary folders.
param([int]$Times = 200, [string[]]$Names = @('test_backup.Restore.test_a_day_that_is_none', 'test_rest.Rest.test_an_earlier_batch_after_a_restart'))
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
& "$root\build.ps1"
& "$root\out\app\runtime\python.exe" -X utf8 -B "$root\tests\again.py" $Times @Names
exit $LASTEXITCODE
