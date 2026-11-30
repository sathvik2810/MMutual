<#
.SYNOPSIS
    Runs the frontend automated test suite.
#>

$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot
$frontendDir = Join-Path $repoRoot "apps\frontend"

Push-Location $frontendDir
try {
    npm.cmd test
    if ($LASTEXITCODE -ne 0) { throw "Frontend test suite failed with exit code $LASTEXITCODE." }
}
finally {
    Pop-Location
}
