# Builds the app into out\app, with the small program for browsers, and its test program into out\checks. Everything it needs is in parts.json or downloaded by it into
# out\cache; nothing is installed. -Cache takes the downloads of another copy. -Test leaves the check of the parts to check.ps1.
# -Engine is the folder with our build of llama.cpp (engines\build.ps1). Without it the app is complete except that it has no model engine.
# -Models is the folder with the files of the built-in engine (engine\manifest.json). A release fetches what is missing there; any other build takes them only if they are there, and is
# complete without them except that DENBOX AI cannot think for itself. -Edition: standard, or extended with the larger model as well.
# -Release is for package.ps1, which makes the installer and the ZIP. It refuses an app with a file that may not be in them, see "microsoft" in parts.json. -Publish gives the files their published names.
param($Cache = "$PSScriptRoot\out\cache", $Engine = "$PSScriptRoot\out\engine", $Models = "$PSScriptRoot\out\models", [ValidateSet('standard', 'extended')]$Edition = 'standard', [switch]$Test, [switch]$Release, [switch]$Publish)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
Set-Location $PSScriptRoot
. .\tools\parts.ps1
if ($Publish) { $Release = $true }
if ($Release -and $Test) { throw 'A release is not a test' }

Remove-Item out\app, out\checks, out\sdk, out\nuget, out\inno, out\tab, host\obj, tab\obj, tests\host\obj -Recurse -Force -ErrorAction SilentlyContinue
New-Item $Cache, $Cache\packages, $Cache\licences, out\app, out\sdk -ItemType Directory -Force | Out-Null
$python = Get-Part 'Python' $Cache
(Get-Content parts.json -Raw | ConvertFrom-Json).parts | Where-Object file -like 'packages/*' | ForEach-Object { $null = Get-Part $_.name $Cache }
$pypdf = Get-Part 'pypdf' $Cache
tar -xf (Get-Part '.NET SDK' $Cache) -C out\sdk
if ($LASTEXITCODE) { throw 'The .NET SDK could not be unpacked' }

# This copy of .NET and these folders only, whatever else is on the PC. It only builds: the app runs on the .NET Framework of Windows.
$env:DOTNET_ROOT = "$PSScriptRoot\out\sdk"; $env:DOTNET_CLI_HOME = "$PSScriptRoot\out"; $env:NUGET_PACKAGES = "$PSScriptRoot\out\nuget"
$env:DOTNET_CLI_TELEMETRY_OPTOUT = $env:DOTNET_NOLOGO = '1'; $env:DOTNET_GENERATE_ASPNET_CERTIFICATE = 'false'
$env:MSBUILDDISABLENODEREUSE = '1'; $env:UseSharedCompilation = 'false'   # no helper stays behind and keeps files open
$dotnet = "$env:DOTNET_ROOT\dotnet.exe"
Write-Host "  info  .NET SDK $(& $dotnet --version)"

foreach ($p in @(@('host\DenboxAI.csproj', 'out\app'), @('tab\DenboxTab.csproj', 'out\tab'), @('tests\host\Checks.csproj', 'out\checks'))) {
  # Only the packages that were just compared with parts.json. If another one is needed, this stops.
  & $dotnet restore $p[0] --source "$Cache\packages" -v q
  if ($LASTEXITCODE) { throw "Restore failed: $($p[0])" }
  & $dotnet build $p[0] -c Release --no-restore -nologo -v q -o $p[1]
  if ($LASTEXITCODE) { throw "Build failed: $($p[0])" }
}

New-Item out\app\tab -ItemType Directory | Out-Null
Copy-Item 'out\tab\DENBOX Tab.exe' out\app\tab   # alone, as a browser starts it: it needs nothing but Windows

tar -xf $python -C out\app
if ($LASTEXITCODE) { throw 'Python could not be unpacked' }
Rename-Item out\app\python runtime
# Not used by the service: installing packages, making other Pythons (venv, with two programs that have Microsoft's C++ runtime inside), windows drawn by Tk with its zlib1.dll, Python's own
# tests, and files for building extensions. Not given out: the two files of Microsoft's C++ runtime that lie beside python.exe. Python uses the one of
# Windows, and the app names Microsoft's page to whoever does not have it (host/VisualC.cs).
Push-Location out\app\runtime
Remove-Item Scripts, include, libs, tcl, Lib\site-packages, Lib\ensurepip, Lib\idlelib, Lib\tkinter, Lib\turtledemo, Lib\turtle.py, Lib\venv, Lib\test, DLLs\_tkinter.pyd, DLLs\tcl86t.dll, DLLs\tk86t.dll, DLLs\zlib1.dll, DLLs\_test*.pyd, DLLs\_ctypes_test.pyd, vcruntime140.dll, vcruntime140_1.dll -Recurse -Force -ErrorAction SilentlyContinue
Pop-Location
New-Item out\app\runtime\Lib\site-packages -ItemType Directory | Out-Null
tar -xf $pypdf -C out\app\runtime\Lib\site-packages   # a wheel is a zip
if ($LASTEXITCODE) { throw 'pypdf could not be unpacked' }

New-Item out\app\service, out\app\contracts, out\app\licences, out\app\upstream\vendor -ItemType Directory -Force | Out-Null
Copy-Item service\*.py, service\triggers.json out\app\service
Copy-Item contracts\bridge.json out\app\contracts
Copy-Item LICENSE, 'installer\READ ME.txt', installer\TERMS.txt out\app
if ($Edition -eq 'extended') { $read = Resolve-Path 'out\app\READ ME.txt'; [IO.File]::WriteAllText($read, [IO.File]::ReadAllText($read).Replace('-Windows-x64', '-Extended-Windows-x64')) }   # the names that package.ps1 gives its files
Copy-Item licences\* out\app\licences -Recurse
(Get-Content parts.json -Raw | ConvertFrom-Json).parts | Where-Object file -like 'licences/*' | ForEach-Object { Copy-Item (Get-Part $_.name $Cache) out\app\licences }
Copy-Item out\nuget\microsoft.web.webview2\*\LICENSE.txt out\app\licences\webview2.txt
Copy-Item out\nuget\microsoft.web.webview2\*\NOTICE.txt out\app\licences\webview2-notice.txt
Copy-Item out\nuget\system.text.json\*\THIRD-PARTY-NOTICES.TXT out\app\licences\dotnet-notices.txt
# What the other packages say about code of others, if it is more than the texts that are there by now.
$there = (Get-ChildItem out\app\licences -File | Get-FileHash).Hash
foreach ($file in Get-Item out\nuget\*\*\*NOTICE* | Where-Object FullName -notlike '*referenceassemblies*') {
  if ((Get-FileHash $file.FullName).Hash -notin $there) { Copy-Item $file.FullName "out\app\licences\notice-$($file.Directory.Parent.Name).txt"; Write-Host "  info  a notice of its own: $($file.Directory.Parent.Name)" }
}
# From the Mac app, unchanged: the page, built from its parts, the store with the two files it loads, and the reader of model files.
$py = Resolve-Path out\app\runtime\python.exe
& $py -X utf8 -B tools\replaced.py out\app; if ($LASTEXITCODE) { throw 'The piece of pypdf could not be replaced' }
& $py -X utf8 -B tools\upstream.py check; if ($LASTEXITCODE) { throw 'upstream\ was changed' }
& $py -X utf8 -B tools\page.py out\app\web\index.html; if ($LASTEXITCODE) { throw 'The page could not be built' }
Copy-Item upstream\store.py, upstream\own.py, upstream\rescue.py, upstream\backends.py, upstream\characters.py, upstream\agent.py, upstream\doctor.py, upstream\servers.py, upstream\knowledge.py, upstream\casestore.py, upstream\caseingest.py, upstream\outgoing.py, upstream\resolve.py, upstream\redact.py, upstream\linked.py, upstream\linked_core.py, upstream\linked_export.py, upstream\linked_extract.py, upstream\linked_formula.py, upstream\linked_store.py, upstream\scene_store.py, upstream\LICENSE, upstream\THIRD_PARTY_NOTICES.md out\app\upstream
Copy-Item upstream\vendor\*LICENSE* out\app\upstream\vendor
Copy-Item upstream\extension out\app\upstream -Recurse   # for Chrome and Edge, only if the person allows one (service\tabwin.py)
Copy-Item upstream\docs, upstream\licences out\app\upstream -Recurse   # only licence texts are in these two
if (Test-Path $Engine) {
  & $py -X utf8 -B engines\build.py verify $Engine engines\built.json; if ($LASTEXITCODE) { throw 'The model engine is not the one on the list' }
  Copy-Item $Engine out\app\engine -Recurse
  foreach ($name in (Get-Content engines\built.json -Raw | ConvertFrom-Json).left_out) { Remove-Item out\app\engine\$name }   # why: docs\ENGINES.md
} else { Write-Host '  info  NO MODEL ENGINE: this app will answer no question' }
if ($Release) { & $py -X utf8 -B tools\builtin.py get $Edition $Models; if ($LASTEXITCODE) { throw 'The files of the built-in engine could not be fetched' } }
if (Test-Path $Models\*.gguf) {
  & $py -X utf8 -B tools\builtin.py put $Edition $Models out\app\builtin; if ($LASTEXITCODE) { throw 'The built-in engine is not the one of its manifest' }
} else { Write-Host '  info  NO BUILT-IN ENGINE: only a build for tests may be without it' }
if ($Release) {   # the program that makes the installer, into a folder of its own; the text of its licence goes along
  $inno = Start-Process (Get-Part 'Inno Setup' $Cache) "/PORTABLE=1 /CURRENTUSER /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR=`"$PSScriptRoot\out\inno`"" -Wait -PassThru
  if ($inno.ExitCode) { throw "Inno Setup could not be unpacked: $($inno.ExitCode)" }
  Copy-Item out\inno\license.txt out\app\licences\inno-setup.txt
}
$kind = if ($Publish) { 'publish' } elseif ($Release) { 'release' }
& $py -X utf8 -B tools\parts.py out\app out\files.txt $kind; if ($LASTEXITCODE -and !$Test) { throw 'The app is not made of known parts only' }
Write-Host 'Built out\app'
