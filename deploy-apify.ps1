<#
.SYNOPSIS
    Validates and deploys all 3 Track 2 Apify Actors once APIFY_TOKEN is provided by the human owner.
.DESCRIPTION
    Human-in-the-Loop Gate: Does NOT log in or create accounts automatically.
    Requires the user to set $env:APIFY_TOKEN after signing up at https://console.apify.com.
#>
[CmdletBinding()]
param(
    [switch]$DryRun,
    [switch]$SkipCliValidate
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Actors = @(
    "sec-edgar-form-d-mcp",
    "structured-pdf-invoice-extractor",
    "domain-intel-geo-auditor"
)

$apifyCmd = Get-Command apify -ErrorAction SilentlyContinue
if (-not $apifyCmd) {
    $runner = { param($argsList) & npx.cmd --yes apify-cli @argsList }
} else {
    $runner = { param($argsList) & apify @argsList }
}

Write-Host "=== Track 2 Apify Actor Pre-Flight Validation ===" -ForegroundColor Cyan

foreach ($actor in $Actors) {
    $dir = Join-Path $Root $actor
    $required = @(
        ".actor\actor.json",
        ".actor\input_schema.json",
        ".actor\output_schema.json",
        ".actor\dataset_schema.json",
        ".actor\pay_per_event.json",
        "Dockerfile",
        "requirements.txt",
        "README.md",
        "src\__main__.py"
    )
    foreach ($rel in $required) {
        $full = Join-Path $dir $rel
        if (-not (Test-Path $full)) {
            throw "Missing required file: $full"
        }
        if ($rel.EndsWith(".json")) {
            $null = Get-Content -Raw $full | ConvertFrom-Json
        }
    }

    $actorJson = Get-Content -Raw (Join-Path $dir ".actor\actor.json") | ConvertFrom-Json
    if ($actorJson.actorSpecification -ne 1) {
        throw "$actor/.actor/actor.json must set actorSpecification = 1"
    }
    if ($actorJson.version -notmatch '^\d+\.\d+$') {
        throw "$actor/.actor/actor.json version '$($actorJson.version)' must match Apify [Number].[Number] format (e.g. '1.0')"
    }
    if ($actorJson.usesStandbyMode -and -not $actorJson.webServerSchema) {
        throw "$actor enables usesStandbyMode without webServerSchema"
    }

    $inputSchema = Get-Content -Raw (Join-Path $dir ".actor\input_schema.json") | ConvertFrom-Json
    foreach ($prop in $inputSchema.properties.PSObject.Properties) {
        if (-not $prop.Value.description) {
            throw "$actor/.actor/input_schema.json property '$($prop.Name)' is missing required description"
        }
    }

    if (-not $SkipCliValidate) {
        Push-Location $dir
        try {
            $env:APIFY_CLI_DISABLE_TELEMETRY = "1"
            & $runner @("validate-schema")
            if ($LASTEXITCODE -ne 0) {
                throw "apify validate-schema failed for $actor (exit $LASTEXITCODE)"
            }
        } finally {
            Pop-Location
        }
    }

    Write-Host "[OK] Validated schemas & manifests for $actor" -ForegroundColor Green
}

if ($DryRun) {
    Write-Host "DryRun completed cleanly. No remote API calls made." -ForegroundColor Yellow
    exit 0
}

if (-not $env:APIFY_TOKEN) {
    Write-Error "APIFY_TOKEN environment variable is not set. Complete HITL Apify signup first, then run: `$env:APIFY_TOKEN='apify_api_...'; .\deploy-apify.ps1"
    exit 1
}

& $runner @("login", "--token", $env:APIFY_TOKEN)
if ($LASTEXITCODE -ne 0) { throw "Apify login failed." }

foreach ($actor in $Actors) {
    $dir = Join-Path $Root $actor
    Write-Host "=== Pushing $actor ===" -ForegroundColor Cyan
    Push-Location $dir
    try {
        & $runner @("push")
        if ($LASTEXITCODE -ne 0) { throw "Failed to push $actor" }
        Write-Host "[DEPLOYED] $actor" -ForegroundColor Green
    } finally {
        Pop-Location
    }
}

Write-Host "All 3 actors pushed. Next step in Apify Console: verify Limited Permissions + configure Pay-Per-Event pricing from .actor/pay_per_event.json and publish to Store." -ForegroundColor Cyan
