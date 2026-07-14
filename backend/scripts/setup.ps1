<#
.SYNOPSIS  Create the virtual environment and install dependencies.
.DESCRIPTION
    Run from the backend/ folder. Creates .venv (Python 3.12), installs the project with dev extras,
    and copies .env.example to .env if missing.
.EXAMPLE  .\scripts\setup.ps1
#>
$ErrorActionPreference = "Stop"
if (-not (Test-Path ".venv")) {
    Write-Host "Creating virtual environment (.venv) with Python 3.12..."
    py -3.12 -m venv .venv
}
& ".venv\Scripts\python.exe" -m pip install --upgrade pip
& ".venv\Scripts\python.exe" -m pip install -e ".[dev]"
if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Created .env from .env.example - set DATABASE_URL before running."
}
Write-Host "Setup complete. Next: .\scripts\migrate.ps1 then .\scripts\run.ps1"
