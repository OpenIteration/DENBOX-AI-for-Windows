# Card W34, only on GitHub's own Windows machine: the app as a person would use it, with the checked model of engines.json and our engine from the
# cache. An ordinary user copies the app into a folder of its own and does everything else. First the app gets its model by itself, with one press; in
# the middle the connection is cut (tests\host\Fetch.cs). Then the network is closed and this model is used (tests\host\Answers.cs). An
# administrator only builds the app, makes that user, cuts the connection and removes the user again. The model is not kept.
. "$PSScriptRoot\ordinary.ps1"
$root = Split-Path $PSScriptRoot; $source = 'C:\denbox-source'; $place = 'C:\denbox-window'; $kept = "$root\out\window"
foreach ($folder in $source, $place) { if (Test-Path $folder) { throw "$folder is there already" } }
& "$root\build.ps1" -Test
if (!(Test-Path "$root\out\app\engine")) { throw 'The app was built without the engine' }
& $py -I -X utf8 "$root\service\hardware.py"   # on which PC all this was tried
New-Item $source, $place, $kept -ItemType Directory -Force | Out-Null
$authRoot = 'HKLM:\SOFTWARE\Policies\Microsoft\SystemCertificates\AuthRoot'; $noRoots = $null
try {
  New-Them
  Grant-Them $place M
  foreach ($folder in $source, $PSScriptRoot, "$root\out\app", "$root\out\checks", "$root\tests\files") { Grant-Them $folder RX }
  Test-Network $true 'the ordinary user has a network before'
  # They copy the files themselves, so the files are theirs, as after an installation for one user.
  function Copy-AsThem($from, $to, $what) {
    $said = Invoke-AsThem "$env:SystemRoot\System32\robocopy.exe" "`"$from`" `"$to`" $what /NFL /NDL /NJH /NJS /NP" 5
    if ($theirs.ExitCode -ge 8) { throw "Not copied: $said" }
  }
  Copy-AsThem "$root\out\app" "$place\app" '/E'
  Copy-AsThem "$root\out\checks" "$place\checks" '/E'
  Copy-AsThem $PSScriptRoot "$place\checks" 'alone.py'
  Copy-AsThem "$root\tests\files" "$place\checks\files" 'mixed.pdf receipt.png'   # made up; asked about in Answers.cs
  # The program asks for the cut and its end with files in this folder, because only an administrator may change the firewall.
  $signs = "$place\signs"; New-Item $signs -ItemType Directory | Out-Null
  Set-NetFirewallProfile -All -Enabled True
  $rule = New-NetFirewallRule -DisplayName 'DENBOX engines' -Direction Outbound -Action Block -Program "$place\app\runtime\python.exe" -Enabled False
  $cut = Start-ThreadJob -ArgumentList $signs, $rule.Name {
    param($signs, $name)
    foreach ($step in @('cut', 'True'), @('mend', 'False')) {
      while (!(Test-Path "$signs\$($step[0])")) { Start-Sleep -Milliseconds 100 }
      Set-NetFirewallRule -Name $name -Enabled $step[1]
      New-Item "$signs\$($step[0]) done" | Out-Null
    }
  }
  # GitHub's machine has every certificate root already. A new PC does not: there Windows fetches one when a program asks it to check a certificate. So the roots behind huggingface.co
  # go first, and Python alone must refuse the site then. Otherwise this check could not see whether the app gets through on a new PC.
  # GitHub's machine also has a policy that keeps Windows from fetching any root. A new PC has no such policy, so it is away while this check runs.
  $noRoots = (Get-ItemProperty $authRoot -ErrorAction SilentlyContinue).DisableRootAutoUpdate
  if ($null -ne $noRoots) { Remove-ItemProperty $authRoot DisableRootAutoUpdate }
  function Get-Roots { 'LocalMachine\Root', 'LocalMachine\AuthRoot', 'LocalMachine\CA', 'CurrentUser\Root', 'CurrentUser\CA' | ForEach-Object { Get-ChildItem "Cert:\$_" -ErrorAction SilentlyContinue } | Where-Object Subject -match 'O=Amazon\b|O="?Starfield' }
  wevtutil.exe set-log Microsoft-Windows-CAPI2/Operational /enabled:true /maxsize:33554432
  $had = @(Get-Roots | Select-Object -ExpandProperty Subject -Unique)
  Get-Roots | ForEach-Object { Remove-Item $_.PSPath -ErrorAction SilentlyContinue }
  $policy = Get-ItemProperty $authRoot -ErrorAction SilentlyContinue
  Write-Host "  removed: $($had -join '; '); left: $(@(Get-Roots).Count); a policy against fetching roots: $([bool]$policy.DisableRootAutoUpdate) (before: $([bool]$noRoots))"
  $alone = Invoke-AsThem $py "-I `"$PSScriptRoot\roots.py`"" 2
  if ($alone -like 'refused*issuer*') { Write-Host "  ok    without its root, Python alone does not accept huggingface.co: $alone" }
  else { Write-Host "  FAIL  this check cannot see a missing root, Python alone says: $alone"; $bad = $true }
  $said = Invoke-AsThem "$place\checks\Checks.exe" "--download `"$place\app`" `"$place\own data`" `"$signs`" `"$place\pictures`"" 13
  $said | Tee-Object "$kept\download.txt" | Write-Host
  if ($theirs.ExitCode) { Write-Host "  FAIL  the download ended with $($theirs.ExitCode)"; $bad = $true }
  if ($theirs.ExitCode) {
    Get-WinEvent -LogName Microsoft-Windows-CAPI2/Operational -ErrorAction SilentlyContinue | Group-Object Id | ForEach-Object { Write-Host "  see   events $($_.Name): $($_.Count)" }
    Get-WinEvent -LogName Microsoft-Windows-CAPI2/Operational -ErrorAction SilentlyContinue | Where-Object { $_.Level -le 3 -or $_.Id -in 40, 41, 42, 50, 51, 52, 53, 80, 81, 82, 90 } | Select-Object -First 25 | ForEach-Object { $x = $_.ToXml(); Write-Host "  see   $($_.Id) $($x.Substring(0, [Math]::Min(2500, $x.Length)))" }
    foreach ($k in 'HKLM:\SOFTWARE\Microsoft\SystemCertificates\AuthRoot\AutoUpdate', 'HKLM:\SOFTWARE\Policies\Microsoft\SystemCertificates\AuthRoot', 'HKLM:\SOFTWARE\Policies\Microsoft\SystemCertificates\ChainEngine\Config') {
      $v = Get-ItemProperty $k -ErrorAction SilentlyContinue
      Write-Host "  see   $k : $(if ($v) { ($v.PSObject.Properties | Where-Object Name -notlike 'PS*' | ForEach-Object { if ($_.Value -is [byte[]]) { "$($_.Name)=$($_.Value.Length) bytes" } else { "$($_.Name)=$($_.Value)" } }) -join '; ' } else { 'not there' })"
    }
    New-Item "$place\seen" -ItemType Directory | Out-Null
    Grant-Them "$place\seen" M
    Write-Host (Invoke-AsThem $py "-I -B `"$PSScriptRoot\certsee.py`" `"$place\app\service`" `"$place\seen`"" 2)
    Write-Host (Invoke-AsThem "$env:SystemRoot\System32\certutil.exe" "-user -verify -urlfetch `"$place\seen\sent0.cer`"" 3)
  }
  Write-Host "  in the store now: $(@(Get-Roots | Select-Object -ExpandProperty Subject -Unique) -join '; ')"
  Stop-Job $cut; Receive-Job $cut -ErrorAction Continue | Write-Host
  Copy-Item "$place\pictures\*.png" $kept -ErrorAction SilentlyContinue
  # What the app has downloaded is looked at here once more, by an administrator with the hashes of engines.json. The rest goes on with the smallest model, which
  # answers quickly on this machine; one copy of it belongs to somebody else than the user.
  $plan = Get-Content "$PSScriptRoot\engines.json" -Raw -Encoding utf8 | ConvertFrom-Json
  $small = $plan.downloads | Where-Object file -eq 'model.gguf'
  $got = Get-ChildItem "$place\own data\data\models\*.gguf"
  $known = @($small) + $plan.candidates | Where-Object { @($got).Count -eq 1 -and $_.sha256 -eq (Get-FileHash $got -Algorithm SHA256).Hash }
  if (!$known) { throw 'The app has not downloaded a model of the list, so there is nothing to ask' }
  Write-Host "  ok    the app took $($known.name), and every byte of it is right"
  Get-Checked @($small) $source
  Block-Network "$place\app\DENBOX AI.exe", "$place\app\runtime\python.exe", "$place\app\engine\llama-server.exe", "$place\checks\Checks.exe"
  Test-Network $false 'and none with the rules'
  if ($bad) { throw 'The rest was not started' }
  $model = "$place\Models 模型\model.gguf"
  Copy-AsThem $source (Split-Path $model) 'model.gguf'
  $owner = (Get-Acl $model).Owner
  if ($owner -notlike "*\$user") { throw "The model belongs to $owner" }
  $said = Invoke-AsThem "$place\checks\Checks.exe" "--answer `"$place\app`" `"$model`" `"$source\model.gguf`" `"$place\pictures`"" 15
  $said | Tee-Object "$kept\said.txt" | Write-Host
  if ($theirs.ExitCode) { Write-Host "  FAIL  the check ended with $($theirs.ExitCode)"; $bad = $true }
  Copy-Item "$place\pictures\*.png" $kept -ErrorAction SilentlyContinue
}
finally {
  if ($null -ne $noRoots) { Set-ItemProperty $authRoot DisableRootAutoUpdate $noRoots -Type DWord }
  Remove-Them
}
if ($bad) { exit 1 }
exit 0
