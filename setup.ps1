# Claude Desktop Pet - one-command installer (Windows)
# Detects Python, builds the icon, creates a silent launcher + shortcuts,
# and wires the pet into Claude Code's global hooks. Re-runnable / idempotent.

$ErrorActionPreference = "Stop"
$petDir = $PSScriptRoot
Write-Host "Installing Claude Desktop Pet from $petDir" -ForegroundColor Cyan

# 1. Find Python + pythonw (and verify tkinter)
$python = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $python) { $python = (Get-Command py -ErrorAction SilentlyContinue).Source }
if (-not $python) { Write-Error "Python 3.8+ not found on PATH. Install from python.org (include tcl/tk)."; exit 1 }

$pythonw = (Get-Command pythonw -ErrorAction SilentlyContinue).Source
if (-not $pythonw) { $pythonw = $python -replace 'python\.exe$', 'pythonw.exe' }
if (-not (Test-Path $pythonw)) { $pythonw = $python }   # fall back; pet still runs

& $python -c "import tkinter" 2>$null
if ($LASTEXITCODE -ne 0) { Write-Error "This Python has no tkinter. Reinstall Python with the 'tcl/tk' option."; exit 1 }
Write-Host "  Python : $python"
Write-Host "  Pythonw: $pythonw"

# 2. Build the pet icon
& $python (Join-Path $petDir "make_icon.py")

# 3. Silent VBS launcher (no console window ever)
$vbs = Join-Path $petDir "Wake Claude Pet.vbs"
@"
Set sh = CreateObject("WScript.Shell")
sh.CurrentDirectory = "$petDir"
sh.Run """$pythonw"" claude_pet.py", 0, False
"@ | Set-Content -Encoding ASCII -Path $vbs
Write-Host "  Launcher: $vbs"

# 4. Desktop + Start Menu shortcuts
$icon = Join-Path $petDir "claude_pet.ico"
$ws = New-Object -ComObject WScript.Shell
$targets = @([Environment]::GetFolderPath('Desktop'),
             (Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'))
foreach ($loc in $targets) {
  $lnk = Join-Path $loc 'Claude Pet.lnk'
  $s = $ws.CreateShortcut($lnk)
  $s.TargetPath = 'C:\Windows\System32\wscript.exe'
  $s.Arguments = '"' + $vbs + '"'
  $s.WorkingDirectory = $petDir
  if (Test-Path $icon) { $s.IconLocation = "$icon,0" }
  $s.Description = 'Claude Desktop Pet'
  $s.Save()
  Write-Host "  Shortcut: $lnk"
}

# 5. Wire Claude Code hooks (robust JSON merge via Python; backs up original)
& $python (Join-Path $petDir "install_hooks.py")

Write-Host ""
Write-Host "Done!  Launch from the Desktop 'Claude Pet' icon." -ForegroundColor Green
Write-Host "Restart Claude Code so the pet starts reacting to your sessions." -ForegroundColor Green
Write-Host "Right-click the pet for Theme / states / quit.  Uninstall: .\uninstall.ps1"
