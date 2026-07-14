<#
.SYNOPSIS  Drop and recreate the schema (alembic downgrade base; upgrade head).
.DESCRIPTION  DESTRUCTIVE - deletes all data. Prompts for confirmation unless -Force.
.EXAMPLE  .\scripts\reset_database.ps1 -Force
#>
param([switch]$Force)
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\_common.ps1"
if (-not $Force) {
    $answer = Read-Host "This DROPS and recreates all tables (all data lost). Type 'yes' to continue"
    if ($answer -ne "yes") { Write-Host "Aborted."; exit 1 }
}
$python = Get-ProjectPython
& $python -m alembic downgrade base
& $python -m alembic upgrade head
Write-Host "Database reset complete."
