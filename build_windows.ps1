$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectRoot

python -m pip install --upgrade pyinstaller
python -m PyInstaller --noconfirm --clean ScreenMindAI.spec
Write-Host "Build complete: $ProjectRoot\dist\ScreenMindAI.exe"
