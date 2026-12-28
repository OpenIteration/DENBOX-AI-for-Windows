# Makes the files to give out, into out\dist: the installer, the portable ZIP and their SHA-256. Nothing is published or signed.
# -Engine and -Cache as in build.ps1. It stops when something in the app may not be given out. -Publish gives the files their published names; without it
# their names say PRIVATE-TEST. installer\check.ps1 then tries them as an ordinary user.
param($Cache = "$PSScriptRoot\out\cache", $Engine = "$PSScriptRoot\out\engine", [switch]$Publish)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
Remove-Item out\dist -Recurse -Force -ErrorAction SilentlyContinue
& .\build.ps1 -Release -Publish:$Publish -Cache $Cache -Engine $Engine
New-Item out\dist -ItemType Directory | Out-Null
$version = [regex]::Match((Get-Content Common.props -Raw), '<Version>([\d.]+)</Version>').Groups[1].Value
$name = "DENBOX-AI-$version-Windows-x64"
$py = Resolve-Path out\app\runtime\python.exe
& $py -X utf8 -B tools\upstream.py published; if ($LASTEXITCODE) { throw 'The pinned Mac commit is not published' }
& $py -X utf8 -B tools\package.py zip out\app "out\dist\$name.zip" $PSScriptRoot $env:USERPROFILE $env:COMPUTERNAME; if ($LASTEXITCODE) { throw 'The app names this machine' }
& out\inno\ISCC.exe /Qp "/DVersion=$version" "/DApp=$PSScriptRoot\out\app" "/DOut=$PSScriptRoot\out\dist" installer\DENBOX.iss; if ($LASTEXITCODE) { throw 'The installer could not be made' }
# Files that are not made for publishing say so in their names. Nothing inside them differs, so their hashes can be compared with those of the published ones.
if (!$Publish) { (Get-ChildItem out\dist) | Rename-Item -NewName { $_.Name.Replace('-x64', '-x64-PRIVATE-TEST') } }
$sums = Get-ChildItem out\dist | ForEach-Object { "$((Get-FileHash $_ -Algorithm SHA256).Hash.ToLower())  $($_.Name)`n" }
[IO.File]::WriteAllText("$PSScriptRoot\out\dist\SHA256SUMS.txt", -join $sums)
if (!$Publish) { Set-Content 'out\dist\PRIVATE TEST BUILD.txt' 'Private test build, not for passing on. Files for others come only from the release page.' }
Get-ChildItem out\dist | ForEach-Object { Write-Host "  $([math]::Round($_.Length / 1MB, 1)) MB  $($_.Name)" }
