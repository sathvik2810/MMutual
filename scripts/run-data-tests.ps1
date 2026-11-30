<#
.SYNOPSIS
    Evaluates every page in the current filled-cheque PDF through the API workflow.
#>

$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot
$backendDir = Join-Path $repoRoot "apps\backend"
$backendPython = Join-Path $backendDir ".venv311\Scripts\python.exe"

Push-Location $backendDir
try {
    & $backendPython "scripts\evaluate_filled_cheques.py" --phase after
    if ($LASTEXITCODE -ne 0) { throw "Filled-cheque evaluation failed with exit code $LASTEXITCODE." }
}
finally {
    Pop-Location
}
