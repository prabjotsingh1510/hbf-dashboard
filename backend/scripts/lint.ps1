<#
.SYNOPSIS  Lint with ruff. Use -Fix to auto-fix.
.EXAMPLE  .\scripts\lint.ps1 -Fix
#>
param([switch]$Fix)
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\_common.ps1"
$ruffArgs = @("-m", "ruff", "check", "app", "tests")
if ($Fix) { $ruffArgs += "--fix" }
& (Get-ProjectPython) @ruffArgs
