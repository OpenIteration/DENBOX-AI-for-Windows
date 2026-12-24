# Card W16, only on GitHub's own Windows machine: downloads the three files of engines.json, checks their hashes, lists the packages, and
# measures as an ordinary user whose programs cannot reach the network. The results go to out\engines\results; nothing else is kept.
. "$PSScriptRoot\ordinary.ps1"
$work = Join-Path (Split-Path $PSScriptRoot) 'out\engines'
$measure = Join-Path $PSScriptRoot 'measure.py'
& $py -I -X utf8 (Join-Path (Split-Path $PSScriptRoot) 'service\hardware.py')   # on which PC all this was tried
Remove-Item $work -Recurse -Force -ErrorAction SilentlyContinue
New-Item "$work\results" -ItemType Directory -Force | Out-Null
Get-Checked ((Get-Content "$PSScriptRoot\engines.json" -Raw -Encoding utf8 | ConvertFrom-Json).downloads | Where-Object file -ne 'second.gguf') $work
Expand-Archive "$work\llama.zip" "$work\llama"
Copy-Item "$work\llama" "$work\plain" -Recurse
Get-ChildItem "$work\plain\ggml-cpu-*.dll" | Where-Object Name -ne 'ggml-cpu-x64.dll' | Remove-Item
if (!(Test-Path "$work\plain\ggml-cpu-x64.dll")) { throw 'There is no plain x64 part in the package' }
try {
  New-Them
  Grant-Them $work RX
  Grant-Them "$work\results" M
  Grant-Them $PSScriptRoot RX
  & $py -I $measure files $work   # after the rights: what it makes takes them from the folder
  if ($LASTEXITCODE) { throw 'The packages could not be listed' }
  Test-Network $true 'the ordinary user has a network before'
  Block-Network $py, "$work\llama\llama-server.exe", "$work\plain\llama-server.exe", "$work\llamafile.exe"
  Test-Network $false 'and none with the rules'
  if ($bad) { throw 'The engines were not started' }
  Invoke-AsThem $py "-I `"$measure`" all `"$work`"" 20 | Write-Host
  if ($theirs.ExitCode) { Write-Host "  FAIL  the measuring ended with $($theirs.ExitCode)"; $bad = $true }
  Remove-NetFirewallRule -DisplayName 'DENBOX engines'
  Test-Network $true 'and again without the rules'
}
finally { Remove-Them }
Get-ChildItem "$work\results" | ForEach-Object { Write-Host "  info  $($_.Name) $($_.Length)" }
if ($bad) { exit 1 }
exit 0
