<#
.SYNOPSIS
    Runs the backend automated test suite.
#>

$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot
$backendDir = Join-Path $repoRoot "apps\backend"

Push-Location $backendDir
try {
    & ".venv311\Scripts\python.exe" -m pytest -v
    if ($LASTEXITCODE -ne 0) { throw "Backend test suite failed with exit code $LASTEXITCODE." }
}
finally {
    Pop-Location
}
