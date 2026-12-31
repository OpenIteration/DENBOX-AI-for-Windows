# Only on GitHub's own Windows machine: the whole way of a release at its true size, without a release. It makes the installer and the ZIP with package.ps1 and tries them with installer\check.ps1, also over the
# published version before this one, back to it and forward again. Every step says how long it took, how much room it needed, and what is on the disk to the byte.
# The app gets a made-up model file of -Bytes bytes that cannot be compressed: it is installed like a real one, and it cannot think. With -Real it gets the one of engine\manifest.json instead.
# Nothing of it is given out: the files say PRIVATE-TEST in their names, and at the end they are deleted, whatever happened. Pictures and logs stay in out\package.
param([switch]$Real, [long]$Bytes = 1870000000)
. "$PSScriptRoot\..\engines\ordinary.ps1"
$root = Split-Path $PSScriptRoot; Set-Location $root
$before = @{name = 'the published version'; version = '0.4.0'; file = 'DENBOX-AI-0.4.0-Windows-x64-Setup.exe'; size = 20320423; sha256 = 'be679bd7fa7f3560632e65960bc6b1fa254685f41b75a1df39768919afab3854'}
$before.url = "https://github.com/OpenIteration/DENBOX-AI-for-Windows/releases/download/v$($before.version)/$($before.file)"
$clock = [Diagnostics.Stopwatch]::StartNew(); $code = 1
function Say-Time($what) { Write-Host "  info  ${what}: $([math]::Round($clock.Elapsed.TotalSeconds, 1)) s; free on $((Get-PSDrive -PSProvider FileSystem | Where-Object Free | ForEach-Object { "$($_.Name): $($_.Free)" }) -join ', ') bytes"; $clock.Restart() }
New-Item out\package, out\earlier, out\models -ItemType Directory -Force | Out-Null
Start-Transcript out\package\trial.txt | Out-Null
try {
  Say-Time 'at the beginning'
  Get-Checked @($before) 'out\earlier'
  if ($Real) { & $py -X utf8 -B tools\builtin.py get standard out\models } else { & $py -X utf8 -B tools\builtin.py stand-in out\models $Bytes engine\manifest.json }
  if ($LASTEXITCODE) { throw 'There is no model file' }
  Say-Time 'the model file'
  & .\package.ps1
  Say-Time 'the app, the installer, the ZIP and their hashes'
  Get-Item out\dist\*, out\models\* | ForEach-Object { Write-Host "  info  $($_.Length) bytes  $($_.Name)" }
  $app = Get-ChildItem out\app -Recurse -File; $large = $app | Where-Object Extension -eq '.gguf'
  Write-Host "  info  $(($app | Measure-Object Length -Sum).Sum) bytes  the app in $($app.Count) files, $(($large | Measure-Object Length -Sum).Sum) of them the model"
  & .\installer\check.ps1 -Earlier "$root\out\earlier\$($before.file)"; $code = $LASTEXITCODE
  Say-Time 'all that was tried'
}
finally {
  Say-Time 'up to here'
  $made = { 'out\dist', 'out\models', 'out\app', 'out\earlier', 'C:\denbox package' | Where-Object { Test-Path -LiteralPath $_ } }   # asked for a folder that is not there, Get-ChildItem -Recurse looks for its name on the whole disk
  & $made | ForEach-Object { Remove-Item -LiteralPath $_ -Recurse -Force -ErrorAction SilentlyContinue }
  $left = @(& $made) + @(Get-ChildItem out -Recurse -File -ErrorAction SilentlyContinue | Where-Object Length -gt 300MB); Say-Time "deleted again, $($left.Count) of the large folders and files left"
  Stop-Transcript | Out-Null
}
exit $code
