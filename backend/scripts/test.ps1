<#
.SYNOPSIS  Run the test suite (pytest). Extra args pass through, e.g. .\scripts\test.ps1 tests/api -k health
#>
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\_common.ps1"
& (Get-ProjectPython) -m pytest @args
