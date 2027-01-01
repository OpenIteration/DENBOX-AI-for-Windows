# Makes the files to give out, into out\dist: the installer, the portable ZIP and their SHA-256. Nothing is published or signed.
# -Engine and -Cache as in build.ps1. It stops when something in the app may not be given out. -Publish gives the files their published names; without it
# their names say PRIVATE-TEST. -Edition as in build.ps1. No file is as large as 2 GiB, because a release page of GitHub takes none: where the app is larger, the installer gets files
# Setup-1.bin and so on beside it, and the ZIP comes in pieces. installer\check.ps1 then tries them as an ordinary user.
param($Cache = "$PSScriptRoot\out\cache", $Engine = "$PSScriptRoot\out\engine", $Models = "$PSScriptRoot\out\models", [ValidateSet('standard', 'extended')]$Edition = 'standard', [switch]$Publish)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
Remove-Item out\dist -Recurse -Force -ErrorAction SilentlyContinue
& .\build.ps1 -Release -Publish:$Publish -Cache $Cache -Engine $Engine -Models $Models -Edition $Edition
New-Item out\dist -ItemType Directory | Out-Null
$version = [regex]::Match((Get-Content Common.props -Raw), '<Version>([\d.]+)</Version>').Groups[1].Value
$name = "DENBOX-AI-$version-Windows-x64"
if ($Edition -eq 'extended') { $name = $name.Replace('-Windows', '-Extended-Windows') }
$most = 1900000000; $never = 2147483648   # bytes of one piece, and what no file may have
$py = Resolve-Path out\app\runtime\python.exe
& $py -X utf8 -B tools\upstream.py published; if ($LASTEXITCODE) { throw 'The pinned Mac commit is not published' }
& $py -X utf8 -B tools\package.py zip out\app "out\dist\$name.zip" $PSScriptRoot $env:USERPROFILE $env:COMPUTERNAME; if ($LASTEXITCODE) { throw 'The app names this machine' }
& $py -X utf8 -B tools\builtin.py lines out\app\builtin out\builtin.iss; if ($LASTEXITCODE) { throw 'The lines for the installer could not be written' }
$pieces = @(if ((Get-ChildItem out\app -Recurse -File | Measure-Object Length -Sum).Sum -ge $never) { "/DSlice=$most" })   # the installer is never larger than the app. A list also with one word in it: @pieces of a single word would be its letters
$whole = @(if ((Get-Item "out\dist\$name.zip").Length -ge $never) { "$((Get-FileHash "out\dist\$name.zip" -Algorithm SHA256).Hash.ToLower())  $name.zip`n" })   # the number of the ZIP that a person joins from its pieces
if ($whole) { & $py -X utf8 -B tools\package.py cut "out\dist\$name.zip" $most; if ($LASTEXITCODE) { throw 'The ZIP could not be cut' } }
& out\inno\ISCC.exe /Qp "/DVersion=$version" "/DOutName=$(if ($pieces -and !$Publish) { $name.Replace('-x64', '-x64-PRIVATE-TEST') } else { $name })-Setup" "/DApp=$PSScriptRoot\out\app" "/DOut=$PSScriptRoot\out\dist" "/DBuiltin=$PSScriptRoot\out\builtin.iss" @pieces installer\DENBOX.iss; if ($LASTEXITCODE) { throw 'The installer could not be made' }
$bins = @(Get-ChildItem out\dist\*-Setup-*.bin | Sort-Object { [int]($_.BaseName -replace '.*-', '') })
for ($i = 0; $i -lt $bins.Count; $i++) { if (($bins[$i].Length + 8000000 -lt $most) -ne ($i -eq $bins.Count - 1)) { throw "$($bins[$i].Name) has a size by which Setup cannot tell which piece is the last one. Take another size for the pieces" } }
# Files that are not made for publishing say so in their names. Nothing inside them differs, so their hashes can be compared with those of the published ones. Only an installer in pieces has that
# name from the start, because it looks for its pieces by the name with which it was made.
if (!$Publish) { (Get-ChildItem out\dist | Where-Object Name -notlike '*PRIVATE-TEST*') | Rename-Item -NewName { $_.Name.Replace('-x64', '-x64-PRIVATE-TEST') } }
if (!$Publish) { $whole = @($whole | ForEach-Object { $_.Replace('-x64', '-x64-PRIVATE-TEST') }) }
$sums = @(Get-ChildItem out\dist | ForEach-Object { "$((Get-FileHash $_ -Algorithm SHA256).Hash.ToLower())  $($_.Name)`n" }) + $whole
[IO.File]::WriteAllText("$PSScriptRoot\out\dist\SHA256SUMS.txt", -join $sums)
if (!$Publish) { Set-Content 'out\dist\PRIVATE TEST BUILD.txt' 'Private test build, not for passing on. Files for others come only from the release page.' }
Get-ChildItem out\dist | ForEach-Object { Write-Host "  $([math]::Round($_.Length / 1MB, 1)) MB  $($_.Name)" }
if ($large = Get-ChildItem out\dist | Where-Object Length -ge $never) { throw "2 GiB or more, which a release page of GitHub does not take: $($large.Name -join ', ')" }
