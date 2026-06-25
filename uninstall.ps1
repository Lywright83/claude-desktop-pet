# Claude Desktop Pet - uninstaller (Windows)
$ErrorActionPreference = "SilentlyContinue"
$petDir = $PSScriptRoot
Write-Host "Uninstalling Claude Desktop Pet..." -ForegroundColor Cyan

# 1. Stop the running pet
Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*claude_pet.py*' } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force }

# 2. Remove shortcuts
$targets = @([Environment]::GetFolderPath('Desktop'),
             (Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'))
foreach ($loc in $targets) {
  $lnk = Join-Path $loc 'Claude Pet.lnk'
  if (Test-Path $lnk) { Remove-Item $lnk -Force; Write-Host "  removed $lnk" }
}

# 3. Restore Claude Code hooks
$python = (Get-Command python -ErrorAction SilentlyContinue).Source
if ($python) { & $python (Join-Path $petDir "uninstall_hooks.py") }

Write-Host "Done. The pet files remain in $petDir (delete the folder to remove them)." -ForegroundColor Green
