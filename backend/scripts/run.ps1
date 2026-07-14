<#
.SYNOPSIS  Start the FastAPI dev server (uvicorn).
.DESCRIPTION  Run from backend/. Port defaults to APP_PORT env or 8000. Reload is on unless -NoReload.
.EXAMPLE  .\scripts\run.ps1 -Port 8080
#>
param([int]$Port = 0, [switch]$NoReload)
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\_common.ps1"
if ($Port -eq 0) { $Port = if ($env:APP_PORT) { [int]$env:APP_PORT } else { 8000 } }
$python = Get-ProjectPython
$uvicornArgs = @("-m", "uvicorn", "app.main:app", "--port", $Port)
if (-not $NoReload) { $uvicornArgs += "--reload" }
& $python @uvicornArgs
