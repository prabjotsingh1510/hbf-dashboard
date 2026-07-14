<#
.SYNOPSIS  Apply database migrations (alembic upgrade). Target revision defaults to 'head'.
.EXAMPLE  .\scripts\migrate.ps1            # upgrade to head
.EXAMPLE  .\scripts\migrate.ps1 -Revision +1
#>
param([string]$Revision = "head")
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\_common.ps1"
& (Get-ProjectPython) -m alembic upgrade $Revision
