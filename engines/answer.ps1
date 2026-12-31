# Cards W17 and W25, only on GitHub's own Windows machine, after build.ps1: the engine we built answers with the two models that engines.json names under
# `candidates`, through engine.py, as it will in the app. A model may get into the app only after it has passed here. An ordinary user runs it, with no
# network. The models are not kept.
param([ValidateSet("try", "commands")][string]$What = "try")   # commands: the test for Computer use (service/comptest.py)
. "$PSScriptRoot\ordinary.ps1"
$root = Split-Path $PSScriptRoot; $engine = "$root\out\engine"; $work = 'C:\llama-answer'
& $py -I "$PSScriptRoot\build.py" verify $engine "$root\out\engine.json"
if ($LASTEXITCODE) { throw 'There is no engine, or not the one that was built' }
# The app leaves these out, so nothing here uses them either (docs/ENGINES.md).
New-Item "$root\out\left out" -ItemType Directory -Force | Out-Null
foreach ($name in (Get-Content "$PSScriptRoot\built.json" -Raw -Encoding utf8 | ConvertFrom-Json).left_out) { Move-Item "$engine\$name" "$root\out\left out" }
& $py -I -X utf8 "$root\service\hardware.py"   # on which PC all this was tried
if (Test-Path $work) { throw "$work is there already" }
New-Item $work -ItemType Directory | Out-Null
try {
  New-Them
  Grant-Them $work M
  Grant-Them $engine RX
  Grant-Them "$root\out\left out" RX
  Grant-Them $PSScriptRoot RX
  Grant-Them "$root\service" RX
  Grant-Them "$root\upstream" RX
  Get-Checked (Get-Content "$PSScriptRoot\engines.json" -Raw -Encoding utf8 | ConvertFrom-Json).candidates $work
  Test-Network $true 'the ordinary user has a network before'
  Block-Network $py, "$engine\llama-server.exe"
  Test-Network $false 'and none with the rules'
  if ($bad) { throw 'The engine was not started' }
  $said = Invoke-AsThem $py "-I -X utf8 -B `"$PSScriptRoot\answer.py`" $What `"$engine`" $work" $(if ($What -eq "try") { 26 } else { 80 })
  $said | Tee-Object "$root\out\engine-answer.txt" | Write-Host
  if ($theirs.ExitCode) { Write-Host "  FAIL  the trial ended with $($theirs.ExitCode)"; $bad = $true }
}
finally { Remove-Them }
if ($bad) { exit 1 }
exit 0
