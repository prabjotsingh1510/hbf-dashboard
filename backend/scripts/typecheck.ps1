<#
.SYNOPSIS  Static type-check with mypy (strict).
#>
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\_common.ps1"
& (Get-ProjectPython) -m mypy app
