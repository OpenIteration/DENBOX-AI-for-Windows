# Card W17, only on GitHub's own Windows machine: builds llama.cpp's server from its source, by build.json. The compiler is unpacked, not installed.
# An ordinary user builds it, with no network. The result is out\engine and the list of its hashes out\engine.json; if both are there, they are only checked.
. "$PSScriptRoot\ordinary.ps1"
$clock = [Diagnostics.Stopwatch]::StartNew()
$out = Join-Path (Split-Path $PSScriptRoot) 'out'
$engine = "$out\engine"; $list = "$out\engine.json"; $build = "$PSScriptRoot\build.py"
if ((Test-Path $engine) -and (Test-Path $list)) {
  Write-Host 'kept from an earlier build'
  & $py -I $build verify $engine $list
  exit $LASTEXITCODE
}
$work = 'C:\llama-build'   # outside of our repository, or llama.cpp would take our commit for its own
if (Test-Path $work) { throw "$work is there already" }
New-Item $work, "$work\temp", $out -ItemType Directory -Force | Out-Null

# What Microsoft's script for its libraries adds, and nothing else of this machine: no token, no setting of GitHub, no other tools.
function Get-Variables {
  $vs = & "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
  "@call `"$vs\VC\Auxiliary\Build\vcvars64.bat`" >nul`r`n@set" | Set-Content "$work\variables.cmd" -Encoding ascii
  $v = @{}
  foreach ($line in cmd.exe /d /c "$work\variables.cmd") {
    $name, $value = $line -split '=', 2
    if ($name -eq 'PATH') { $all = $value } elseif ([Environment]::GetEnvironmentVariable($name) -cne $value) { $v[$name] = $value }
  }
  if (!$v.INCLUDE -or !$v.LIB) { throw "No Microsoft libraries were found in '$vs'" }
  $before = $env:PATH -split ';'
  $tools = 'cmake', 'ninja' | ForEach-Object { Split-Path (Get-Command "$_.exe").Source }
  $v.PATH = (@("$work\llvm\bin") + @($all -split ';' | Where-Object { $_ -and $_ -notin $before }) + $tools + "$env:SystemRoot\System32" + $env:SystemRoot) -join ';'
  foreach ($name in 'SystemRoot', 'SystemDrive', 'ComSpec', 'PATHEXT', 'ProgramData', 'ProgramFiles', 'ProgramFiles(x86)', 'PROCESSOR_ARCHITECTURE', 'NUMBER_OF_PROCESSORS') { $v[$name] = [Environment]::GetEnvironmentVariable($name) }
  foreach ($name in 'TEMP', 'TMP', 'USERPROFILE') { $v[$name] = "$work\temp" }
  $v.SOURCE_DATE_EPOCH = '1'   # what clang writes instead of the time of day
  return $v
}
# Whether LLVM's own release workflow, on a machine of GitHub, made this very file from the tag of this version. GitHub's program asks Sigstore; it gets no token.
function Test-Signed($file) {
  $said = & gh.exe attestation verify $file --bundle "$work\llvm.jsonl" --repo llvm/llvm-project --signer-workflow llvm/llvm-project/.github/workflows/release-binaries.yml --source-ref refs/tags/llvmorg-22.1.8 --deny-self-hosted-runners 2>&1 | Out-String
  if ($LASTEXITCODE -and $file -like '*llvm.exe') { Write-Host $said }
  return !$LASTEXITCODE
}
function Build {
  $before = $clock.Elapsed
  Invoke-AsThem $py "-I `"$build`" make $work" 22 $variables | Write-Host
  if ($theirs.ExitCode -or $bad) { if (Test-Path "$work\log.txt") { Get-Content "$work\log.txt" -Tail 60 | Write-Host }; throw 'llama.cpp was not built' }
  $took = $clock.Elapsed - $before
  Write-Host "  info  built in $([int]$took.TotalSeconds) s"
  return $took
}
try {
  New-Them
  Grant-Them $work M
  Grant-Them $PSScriptRoot RX
  Get-Checked (Get-Content "$PSScriptRoot\build.json" -Raw -Encoding utf8 | ConvertFrom-Json).downloads $work
  & $py -I $build source $work
  if ($LASTEXITCODE) { throw 'The source was not taken' }
  if (!(Test-Signed "$work\llvm.exe")) { throw "The signature of LLVM's file could not be confirmed" }
  if (Test-Signed "$work\llama.cpp.tar.gz") { throw 'The check of the signature takes any file' }
  Write-Host "  ok    LLVM's file is signed by its own release build, and another file is refused"
  & 7z.exe x "$work\llvm.exe" "-o$work\llvm" -y -bso0 -bsp0
  if ($LASTEXITCODE -or !(Test-Path "$work\llvm\bin\clang.exe")) { throw 'LLVM could not be unpacked' }
  $variables = Get-Variables
  Write-Host "  info  ready to build after $([int]$clock.Elapsed.TotalSeconds) s"
  Test-Network $true 'the ordinary user has a network before'
  $cmake = (Get-Command cmake.exe).Source
  Block-Network $py, $cmake
  Test-Network $false 'and none with the rules'
  if ($bad) { throw 'Nothing was built' }
  $took = Build
  & $py -I $build check "$work\made" $list
  if ($LASTEXITCODE) { throw 'The result is not what was expected' }
  # Microsoft's own tool looks for the same thing in another way. It must name what it saw, so that silence is no pass.
  $dumpbin = $variables.PATH -split ';' | Where-Object { $_ } | ForEach-Object { Join-Path $_ 'dumpbin.exe' } | Where-Object { Test-Path $_ } | Select-Object -First 1
  if (!$dumpbin) { throw 'dumpbin was not found' }
  $needs = foreach ($file in Get-ChildItem "$work\made\*" -Include *.exe, *.dll) {
    $said = & $dumpbin /nologo /dependents $file.FullName | Out-String
    if ($LASTEXITCODE -or $said -notmatch 'KERNEL32\.dll') { Write-Host "  FAIL  dumpbin cannot read $($file.Name)"; $bad = $true }
    if ($said -match '(?i)\b(msvcp|vcruntime|concrt)\w*\.dll') { Write-Host "  FAIL  $($file.Name) needs $($Matches[0])"; $bad = $true }
    [regex]::Matches($said, '(?im)^\s+(\S+\.dll)\s*$').ForEach({ $_.Groups[1].Value.ToLower() })
  }
  Write-Host "  info  dumpbin: all together they need $(($needs | Sort-Object -Unique) -join ', ')"
  $plan = Get-Content $list -Raw | ConvertFrom-Json
  $said = Invoke-AsThem "$env:SystemRoot\System32\cmd.exe" "/d /c `"$work\made\llama-server.exe --version 2>&1`"" 2
  if ($said.Contains("version: $($plan.version) (build $($plan.build), commit $($plan.commit))")) { Write-Host "  ok    it starts  $said" } else { Write-Host "  FAIL  it starts and names its version  $said"; $bad = $true }
  Copy-Item "$work\made" $engine -Recurse
  # The same again, if the time allows, to see whether the same source gives the same files. This tells us something; it is no condition.
  if ($clock.Elapsed.TotalMinutes + 1.2 * $took.TotalMinutes -lt 26) {
    $null = Build
    & $py -I $build verify "$work\made" $list
    Write-Host "  info  a second build gave $(if ($LASTEXITCODE) { 'OTHER' } else { 'the same' }) files"
  } else { Write-Host '  info  NOT CHECKED: a second build, there was no time for it' }
  & $py -I $build verify $engine $list
  if ($LASTEXITCODE) { $bad = $true }
}
finally {
  if (Test-Path "$work\log.txt") { Copy-Item "$work\log.txt" "$out\engine-log.txt" }
  Remove-Them
}
Write-Host "  info  $([int]$clock.Elapsed.TotalSeconds) s in all"
if ($bad) { exit 1 }
exit 0
