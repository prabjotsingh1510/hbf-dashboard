# _common.ps1 - shared helper: resolve the Python interpreter (prefer the project venv).
# Dot-source this from other scripts:  . "$PSScriptRoot\_common.ps1"
function Get-ProjectPython {
    if (Test-Path ".venv\Scripts\python.exe") { return ".venv\Scripts\python.exe" }
    return "python"
}
