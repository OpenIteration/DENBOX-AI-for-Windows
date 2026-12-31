# Card W46, only on GitHub's own Windows machine: Computer use as a person goes it (tests\host\Desk.cs), with the largest model of engines.json, our engine from the cache, and the calculator and
# Notepad of Windows. An ordinary user copies the app into a folder of its own and does it without a network. An administrator only builds the app, makes that user and removes it again.
# The model is not kept.
. "$PSScriptRoot\ordinary.ps1"
$root = Split-Path $PSScriptRoot; $source = 'C:\denbox-source'; $place = 'C:\denbox-desk'; $kept = "$root\out\desk"
foreach ($folder in $source, $place) { if (Test-Path $folder) { throw "$folder is there already" } }
& "$root\build.ps1" -Test
if (!(Test-Path "$root\out\app\engine")) { throw 'The app was built without the engine' }
& $py -I -X utf8 "$root\service\hardware.py"   # on which PC all this was tried
New-Item $source, $place, $kept -ItemType Directory -Force | Out-Null
try {
  New-Them
  Grant-Them $place M
  foreach ($folder in $source, $PSScriptRoot, "$root\out\app", "$root\out\checks") { Grant-Them $folder RX }
  # They copy the files themselves, so the files are theirs, as after an installation for one user.
  function Copy-AsThem($from, $to, $what) {
    $said = Invoke-AsThem "$env:SystemRoot\System32\robocopy.exe" "`"$from`" `"$to`" $what /NFL /NDL /NJH /NJS /NP" 5
    if ($theirs.ExitCode -ge 8) { throw "Not copied: $said" }
  }
  Copy-AsThem "$root\out\app" "$place\app" '/E'
  Copy-AsThem "$root\out\checks" "$place\checks" '/E'
  $large = (Get-Content "$PSScriptRoot\engines.json" -Raw -Encoding utf8 | ConvertFrom-Json).candidates | Sort-Object size | Select-Object -Last 1
  Get-Checked @($large) $source
  Copy-AsThem $source "$place\Models" $large.file
  Test-Network $true 'the ordinary user has a network before'
  # First with the network: two lookups for a message, the weather and one public page (Desk.cs).
  Invoke-AsThem "$place\checks\Checks.exe" "--live `"$place\app`" `"$place\Models\$($large.file)`" `"$place\pictures`"" 20 | Tee-Object "$kept\live.txt" | Write-Host
  if ($theirs.ExitCode) { Write-Host "  FAIL  the lookups ended with $($theirs.ExitCode)"; $bad = $true }
  $lookups = $bad; $bad = $false   # what failed until here is counted at the end; what follows starts only without a network
  Block-Network "$place\app\DENBOX AI.exe", "$place\app\runtime\python.exe", "$place\app\engine\llama-server.exe", "$place\checks\Checks.exe"
  Test-Network $false 'and none with the rules'
  if ($bad) { throw 'The rest was not started' }
  $said = Invoke-AsThem "$place\checks\Checks.exe" "--desk `"$place\app`" `"$place\Models\$($large.file)`" `"$place\pictures`"" 35
  $said | Tee-Object "$kept\said.txt" | Write-Host
  if ($theirs.ExitCode) { Write-Host "  FAIL  the check ended with $($theirs.ExitCode)"; $bad = $true }
  Copy-Item "$place\pictures\*.png" $kept -ErrorAction SilentlyContinue
}
finally { Remove-Them }
if ($bad -or $lookups) { exit 1 }
exit 0
