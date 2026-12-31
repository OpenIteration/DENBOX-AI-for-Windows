# Games on a real Windows, only on GitHub's own machine: two windows of our own, real pictures, real keys and hooks, and a person who is played (tests\host\GameLive.cs).
# It takes the keyboard and the mouse of the whole PC. No model and no network is used. What was said, and two pictures of our own window, go to out\game.
# -Front there or new: only one case, a window that comes to the front while keys are pressed, -Times times (tests\host\GameFront.cs).
param([int]$Interruptions = 1100, [string]$Front = '', [int]$Times = 2600)
$ErrorActionPreference = 'Stop'
if ($env:GITHUB_ACTIONS -ne 'true' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted') { throw 'Only on GitHub''s own machine: this takes the keyboard and the mouse.' }
$root = Split-Path $PSScriptRoot; $kept = "$root\out\game"
New-Item $kept -ItemType Directory -Force | Out-Null
& "$root\build.ps1" -Test
$at = "$root\out\checks\Checks.exe"
if (!(Test-Path $at)) { throw 'The checks were not built' }
# The window that is played is a program of its own. build.ps1 has set the folders of .NET.
Remove-Item "$root\out\boats", "$root\tests\host\boats\obj" -Recurse -Force -ErrorAction SilentlyContinue
& "$root\out\sdk\dotnet.exe" restore "$root\tests\host\boats\Boats.csproj" --source "$root\out\cache\packages" -v q
if ($LASTEXITCODE) { throw 'Restore failed: Boats' }
& "$root\out\sdk\dotnet.exe" build "$root\tests\host\boats\Boats.csproj" -c Release --no-restore -nologo -v q -o "$root\out\boats"
if ($LASTEXITCODE) { throw 'Build failed: Boats' }
if ($Front) {
  & $at --game-front $Front $Times 2>&1 | Tee-Object "$kept\front-$Front.txt" | Write-Host
  exit $LASTEXITCODE
}
& "$root\out\app\runtime\python.exe" -X utf8 "$root\tests\test_gamewin.py"
$python = $LASTEXITCODE
& $at --game $kept $Interruptions 2>&1 | Tee-Object "$kept\said.txt" | Write-Host
if ($LASTEXITCODE -or $python) { exit 1 }
exit 0
