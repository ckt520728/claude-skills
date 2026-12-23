# Create .env with random keys and passwords. Never overwrites an existing file.
Set-Location (Join-Path $PSScriptRoot "..")
if (Test-Path .env) { Write-Host ".env already exists; unchanged."; exit 0 }
function New-Key { $b = New-Object byte[] 32; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b); -join ($b | ForEach-Object { $_.ToString("x2") }) }
$t = "SECRET_KEY=$(New-Key)`nFIELD_KEY=$(New-Key)`nDB_OWNER_PASSWORD=$(New-Key)`nDB_APP_PASSWORD=$(New-Key)`nDEMO_MODE=1`nNETWORK_MODE=internal`n"
[IO.File]::WriteAllText((Join-Path (Get-Location) ".env"), $t)
Write-Host ".env created (demo mode)."
