<#
.SYNOPSIS
    Runs the frontend development server (Vite) on port 5173.
#>

$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot
$frontendDir = Join-Path $repoRoot "apps\frontend"

Push-Location $frontendDir
try {
    npm.cmd run dev
    if ($LASTEXITCODE -ne 0) { throw "The frontend development server exited with code $LASTEXITCODE." }
}
finally {
    Pop-Location
}
