<#
.SYNOPSIS  Roll back database migrations (alembic downgrade). Target defaults to one step (-1).
.EXAMPLE  .\scripts\rollback.ps1           # down one revision
.EXAMPLE  .\scripts\rollback.ps1 -Revision base
#>
param([string]$Revision = "-1")
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\_common.ps1"
& (Get-ProjectPython) -m alembic downgrade $Revision
