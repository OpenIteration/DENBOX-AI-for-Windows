# Gets the downloads named in parts.json. Whatever has another hash is removed and refused, also when it lay in the cache.
function Get-Part($name, $cache) {
  $part = (Get-Content (Join-Path $PSScriptRoot '..\parts.json') -Raw | ConvertFrom-Json).parts | Where-Object { $_.name -eq $name }
  $file = Join-Path $cache $part.file
  if (!(Test-Path $file)) { Invoke-WebRequest $part.url -OutFile $file }
  if ((Get-FileHash $file -Algorithm $part.algorithm).Hash -ne $part.hash) { Remove-Item $file; throw "$name is not the expected file. It was removed." }
  return $file
}
