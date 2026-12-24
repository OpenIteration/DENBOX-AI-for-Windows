# What Windows itself says about the interfaces that service/ocr.py calls: name, identifier and methods in their order. For Windows PowerShell 5.1,
# which still reads Windows' own description of them.
foreach ($name in $args) {
  $type = [Type]::GetType("$name, $($name.Substring(0, $name.LastIndexOf('.'))), ContentType=WindowsRuntime")
  if (!$type) { Write-Output "$name | |"; continue }
  $methods = foreach ($m in $type.GetMethods() | Sort-Object MetadataToken) {
    $other = $m.GetCustomAttributesData() | Where-Object { $_.Constructor.DeclaringType.Name -eq 'OverloadAttribute' } | ForEach-Object { $_.ConstructorArguments[0].Value }
    if ($other) { $other } else { $m.Name -replace '^set_', 'put_' }
  }
  Write-Output "$name | $($type.GUID) | $($methods -join ' ')"
}
