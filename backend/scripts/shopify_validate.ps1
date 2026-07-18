<#
.SYNOPSIS
    The Shopify go-live sequence, in the order it must be run.

.DESCRIPTION
    Each stage is a gate: do not proceed to the next until the previous one passes. Nothing here is
    run for you — the script prints the commands and (with -Execute) runs one named stage.

    Credentials come from backend/.env (SHOPIFY_STORE / SHOPIFY_ACCESS_TOKEN / SHOPIFY_API_VERSION).
    See docs/SHOPIFY_LIVE_SETUP.md to obtain a token and docs/SHOPIFY_CHECKLIST.md for the pre-flight.

.PARAMETER Stage
    health | dry-run | limited | validate | historical | resume

.PARAMETER Execute
    Actually run the stage. Without it, the command is printed only.

.EXAMPLE
    .\scripts\shopify_validate.ps1                     # show the whole sequence
    .\scripts\shopify_validate.ps1 -Stage health -Execute
#>
[CmdletBinding()]
param(
    [ValidateSet('health', 'dry-run', 'limited', 'validate', 'historical', 'resume')]
    [string]$Stage,
    [switch]$Execute
)

$ErrorActionPreference = 'Stop'
$python = Join-Path $PSScriptRoot '..\.venv\Scripts\python.exe'
$sync = Join-Path $PSScriptRoot 'shopify_sync.py'

$stages = [ordered]@{
    'health'     = @{ Args = @('--health');                    Desc = '1. Config + database reachable. No API calls, no writes.' }
    'dry-run'    = @{ Args = @('--dry-run');                   Desc = '2. Probe every endpoint read-only. Proves token + scopes. No writes.' }
    'limited'    = @{ Args = @('--last-days', '30');           Desc = '3. Ingest the last 30 days only. First real write.' }
    'validate'   = @{ Args = $null;                            Desc = '4. Compare counts against Shopify Admin (manual — see below).' }
    'historical' = @{ Args = @('--full');                      Desc = '5. Full backfill. Only after step 4 reconciles.' }
    'resume'     = @{ Args = @('--resume');                    Desc = '6. Continue an interrupted run from its checkpoints.' }
}

function Show-Sequence {
    Write-Host ''
    Write-Host 'SHOPIFY GO-LIVE SEQUENCE' -ForegroundColor Cyan
    Write-Host ('=' * 68)
    foreach ($key in $stages.Keys) {
        $s = $stages[$key]
        Write-Host ''
        Write-Host $s.Desc -ForegroundColor Yellow
        if ($null -eq $s.Args) {
            Write-Host '     psql: SELECT count(*) FROM raw.raw_shopify_orders;' -ForegroundColor DarkGray
            Write-Host '     Compare with Shopify Admin > Orders for the same window.' -ForegroundColor DarkGray
        }
        else {
            Write-Host "     python scripts/shopify_sync.py $($s.Args -join ' ')" -ForegroundColor Gray
        }
    }
    Write-Host ''
    Write-Host ('=' * 68)
    Write-Host 'Each stage gates the next. Do not skip to --full.' -ForegroundColor Cyan
    Write-Host 'Run one with: .\scripts\shopify_validate.ps1 -Stage <name> -Execute'
    Write-Host ''
}

if (-not $Stage) { Show-Sequence; exit 0 }

$selected = $stages[$Stage]
if ($null -eq $selected.Args) {
    Write-Host $selected.Desc -ForegroundColor Yellow
    Write-Host 'This stage is a manual reconciliation; nothing to execute.'
    exit 0
}

$command = "python scripts/shopify_sync.py $($selected.Args -join ' ')"
if (-not $Execute) {
    Write-Host $selected.Desc -ForegroundColor Yellow
    Write-Host $command -ForegroundColor Gray
    Write-Host 'Add -Execute to run it.' -ForegroundColor DarkGray
    exit 0
}

Write-Host $selected.Desc -ForegroundColor Yellow
& $python $sync @($selected.Args)
exit $LASTEXITCODE
