# Only on GitHub's own Windows machine: the built-in engine (service\builtin.py) beside the model of a person, both with the real llama.cpp and the smallest model that the app knows, by an
# ordinary user who has no network. Afterwards no program of the engine may be left. The model is not kept.
# With -Real, the app also gets its true built-in engine (engine\manifest.json, 2.5 GB), and it is measured how long that one needs for a decision on this machine without a graphics card,
# and engines\demos.py plays the seven demonstrations with it: first without a network, then with one for what waited, and last without one again.
param([switch]$Real)
. "$PSScriptRoot\ordinary.ps1"
$root = Split-Path $PSScriptRoot; $source = 'C:\denbox-source'; $place = 'C:\denbox-second'
foreach ($folder in $source, $place) { if (Test-Path $folder) { throw "$folder is there already" } }
if ($Real) { & $py -X utf8 -B "$root\tools\builtin.py" get standard "$root\out\models"; if ($LASTEXITCODE) { throw 'The built-in engine could not be fetched' } }
& "$root\build.ps1" -Test
if (!(Test-Path "$root\out\app\engine")) { throw 'The app was built without the engine' }
New-Item $source, $place -ItemType Directory | Out-Null
try {
  New-Them
  Grant-Them $place M
  foreach ($folder in $source, $PSScriptRoot, "$root\engine", "$root\tests", "$root\out\app") { Grant-Them $folder RX }
  $model = & $py -I -X utf8 -c "import json, sys; sys.path.insert(0, sys.argv[1]); import backends; m = min(backends.MODELS, key=lambda m: m['size']); print(json.dumps(dict(name=m['name'], version=m['commit'], file='model.gguf', size=m['size'], sha256=m['sha256'], url='https://huggingface.co/%s/resolve/%s/%s.gguf' % (m['repo'], m['commit'], m['name']))))" "$root\service" | ConvertFrom-Json
  Get-Checked @($model) $source
  # They copy the app themselves, so its files are theirs, as after an installation for one user.
  $said = Invoke-AsThem "$env:SystemRoot\System32\robocopy.exe" "`"$root\out\app`" `"$place\app`" /E /NFL /NDL /NJH /NJS /NP" 5
  if ($theirs.ExitCode -ge 8) { throw "Not copied: $said" }
  Test-Network $true 'the ordinary user has a network before'
  $programs = $py, "$place\app\runtime\python.exe", "$place\app\engine\llama-server.exe"
  Block-Network $programs
  Test-Network $false 'and none with the rules'
  if ($bad) { throw 'The engine was not started' }
  if ($Real) {
    $said = Invoke-AsThem "$place\app\runtime\python.exe" "-I -X utf8 -B `"$PSScriptRoot\second.py`" `"$place\app`" measure `"$place\measured`" `"$source\model.gguf`"" 40
    $said | Tee-Object "$root\out\engine-second.txt" | Write-Host
    if ($theirs.ExitCode) { Write-Host "  FAIL  the measurement ended with $($theirs.ExitCode)"; $bad = $true }
    foreach ($part in 'offline', 'online', 'update') {
      if ($part -eq 'online') { Remove-NetFirewallRule -DisplayName 'DENBOX engines'; Test-Network $true 'the network is there again' }
      if ($part -eq 'update') { Block-Network $programs; Test-Network $false 'and it is gone again' }
      $said = Invoke-AsThem "$place\app\runtime\python.exe" "-I -X utf8 -B `"$PSScriptRoot\demos.py`" `"$place\app`" `"$source\model.gguf`" `"$place\demos`" $part" 25
      $said | Tee-Object "$root\out\engine-second.txt" -Append | Write-Host
      if ($theirs.ExitCode) { Write-Host "  FAIL  the demonstrations, $part, ended with $($theirs.ExitCode)"; $bad = $true }
    }
  }
  $said = Invoke-AsThem "$place\app\runtime\python.exe" "-I -X utf8 -B `"$PSScriptRoot\second.py`" `"$place\app`" `"$source\model.gguf`" `"$place\data`"" 15
  $said | Tee-Object "$root\out\engine-second.txt" -Append:$Real | Write-Host
  if ($theirs.ExitCode) { Write-Host "  FAIL  the trial ended with $($theirs.ExitCode)"; $bad = $true }
  $left = @(Get-CimInstance Win32_Process | Where-Object { "$($_.ExecutablePath)".StartsWith("$place\", 'OrdinalIgnoreCase') })
  if ($left) { Write-Host "  FAIL  still running: $($left.Name -join ', ')"; $bad = $true } else { Write-Host '  ok    no program of it is left' }
}
finally { Remove-Them }
if ($bad) { exit 1 }
exit 0
