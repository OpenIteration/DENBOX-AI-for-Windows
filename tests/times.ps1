# Closes the service 250 times under each condition (tests\closing.py) and measures where the time of a start, a backup and a restore goes (tests\spent.py), in the app as it is built.
# It touches nothing but its own temporary folders.
param([int]$Closes = 250)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
& "$root\build.ps1"
$python = "$root\out\app\runtime\python.exe"
& $python -X utf8 -B "$root\tests\spent.py"
$spent = $LASTEXITCODE
& $python -X utf8 -B "$root\tests\closing.py" $Closes
if ($LASTEXITCODE -or $spent) { throw "times: closing $LASTEXITCODE, spent $spent" }
