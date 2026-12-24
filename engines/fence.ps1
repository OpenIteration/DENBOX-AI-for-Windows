# Card W17, the trial of docs/proposals/engine-fence.md, only on GitHub's own Windows machine: our engine in an AppContainer.
# The engine comes from the cache, the model is the checked one of engines.json. An ordinary user does everything, and its network works,
# because a refusal proves nothing where nothing is allowed. An administrator only makes that user and removes it again.
. "$PSScriptRoot\ordinary.ps1"
$root = Split-Path $PSScriptRoot; $engine = "$root\out\engine"; $work = 'C:\llama-fence'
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
  foreach ($folder in $work, $engine, $PSScriptRoot, "$root\service") { Grant-Them $folder RX }
  Get-Checked ((Get-Content "$PSScriptRoot\engines.json" -Raw -Encoding utf8 | ConvertFrom-Json).downloads | Where-Object file -eq 'model.gguf') $work
  $said = Invoke-AsThem $py "-I -X utf8 -B `"$PSScriptRoot\fence.py`" try `"$engine`" $work\model.gguf" 12
  $said | Tee-Object "$root\out\engine-fence.txt" | Write-Host
  if ($theirs.ExitCode) { Write-Host "  FAIL  the trial ended with $($theirs.ExitCode)"; $bad = $true }
}
finally { Remove-Them }
if ($bad) { exit 1 }
exit 0
