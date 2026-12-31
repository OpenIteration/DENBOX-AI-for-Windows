# Makes the files to give out, into out\dist: the installer, the portable ZIP and their SHA-256. Nothing is published or signed.
# -Engine and -Cache as in build.ps1. It stops when something in the app may not be given out. -Publish gives the files their published names; without it
# their names say PRIVATE-TEST. -Edition as in build.ps1. -Slices makes no file of 2 GiB or more, for a page that takes none: the installer gets files Setup-1.bin and so on beside it, and
# the ZIP comes in pieces. Without it the installer is one file as long as Inno Setup can make one (4.2 GB). installer\check.ps1 then tries them as an ordinary user.
param($Cache = "$PSScriptRoot\out\cache", $Engine = "$PSScriptRoot\out\engine", $Models = "$PSScriptRoot\out\models", [ValidateSet('standard', 'extended')]$Edition = 'standard', [switch]$Slices, [switch]$Publish)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
Remove-Item out\dist -Recurse -Force -ErrorAction SilentlyContinue
& .\build.ps1 -Release -Publish:$Publish -Cache $Cache -Engine $Engine -Models $Models -Edition $Edition
New-Item out\dist -ItemType Directory | Out-Null
$version = [regex]::Match((Get-Content Common.props -Raw), '<Version>([\d.]+)</Version>').Groups[1].Value
$name = "DENBOX-AI-$version-Windows-x64"
if ($Edition -eq 'extended') { $name = $name.Replace('-Windows', '-Extended-Windows') }
$most = 1900000000   # bytes of one piece
$py = Resolve-Path out\app\runtime\python.exe
& $py -X utf8 -B tools\upstream.py published; if ($LASTEXITCODE) { throw 'The pinned Mac commit is not published' }
& $py -X utf8 -B tools\package.py zip out\app "out\dist\$name.zip" $PSScriptRoot $env:USERPROFILE $env:COMPUTERNAME; if ($LASTEXITCODE) { throw 'The app names this machine' }
& $py -X utf8 -B tools\builtin.py lines out\app\builtin out\builtin.iss; if ($LASTEXITCODE) { throw 'The lines for the installer could not be written' }
$pieces = if ($Slices -or (Get-ChildItem out\app -Recurse -File | Measure-Object Length -Sum).Sum -gt 4000000000) { @("/DSlice=$most") } else { @() }
if ($Slices -and (Get-Item "out\dist\$name.zip").Length -gt $most) { & $py -X utf8 -B tools\package.py cut "out\dist\$name.zip" $most; if ($LASTEXITCODE) { throw 'The ZIP could not be cut' } }
& out\inno\ISCC.exe /Qp "/DVersion=$version" "/DOutName=$name-Setup" "/DApp=$PSScriptRoot\out\app" "/DOut=$PSScriptRoot\out\dist" "/DBuiltin=$PSScriptRoot\out\builtin.iss" @pieces installer\DENBOX.iss; if ($LASTEXITCODE) { throw 'The installer could not be made' }
# Files that are not made for publishing say so in their names. Nothing inside them differs, so their hashes can be compared with those of the published ones.
if (!$Publish) { (Get-ChildItem out\dist) | Rename-Item -NewName { $_.Name.Replace('-x64', '-x64-PRIVATE-TEST') } }
$sums = Get-ChildItem out\dist | ForEach-Object { "$((Get-FileHash $_ -Algorithm SHA256).Hash.ToLower())  $($_.Name)`n" }
[IO.File]::WriteAllText("$PSScriptRoot\out\dist\SHA256SUMS.txt", -join $sums)
if (!$Publish) { Set-Content 'out\dist\PRIVATE TEST BUILD.txt' 'Private test build, not for passing on. Files for others come only from the release page.' }
Get-ChildItem out\dist | ForEach-Object { Write-Host "  $([math]::Round($_.Length / 1MB, 1)) MB  $($_.Name)$(if ($_.Length -ge 2GB) { '  2 GiB or more: a release page of GitHub does not take it. Use -Slices' })" }
