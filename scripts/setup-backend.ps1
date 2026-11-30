<#
.SYNOPSIS
    Creates the backend virtual environment and installs dependencies.
#>

$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot
$backendDir = Join-Path $repoRoot "apps\backend"

Push-Location $backendDir
try {
    $venvPython = Join-Path $backendDir ".venv311\Scripts\python.exe"
    $venvWorks = $false
    if (Test-Path -LiteralPath $venvPython) {
        try {
            & $venvPython --version *> $null
            $venvWorks = ($LASTEXITCODE -eq 0)
        }
        catch {
            $venvWorks = $false
        }
    }

    if (-not $venvWorks -and (Test-Path -LiteralPath (Join-Path $backendDir ".venv311"))) {
        Write-Host "Removing the stale Python environment..."
        Remove-Item -LiteralPath (Join-Path $backendDir ".venv311") -Recurse -Force
    }

    if (-not $venvWorks) {
        Write-Host "Creating virtual environment..."
        $pythonLauncher = Get-Command py -ErrorAction SilentlyContinue
        if ($pythonLauncher) {
            & $pythonLauncher.Source -3.11 -m venv .venv311
            if ($LASTEXITCODE -ne 0) { throw "Python launcher failed to create the Python 3.11 environment." }
        }
        else {
            $python311 = Join-Path $env:LOCALAPPDATA "Programs\Python\Python311\python.exe"
            if (-not (Test-Path -LiteralPath $python311)) {
                throw "Python 3.11 was not found. Install Python 3.11 or make the Python launcher available."
            }
            & $python311 -m venv .venv311
            if ($LASTEXITCODE -ne 0) { throw "Python 3.11 failed to create the virtual environment." }
        }
    }

    Write-Host "Installing backend dependencies..."
    & $venvPython -m pip install --upgrade pip
    if ($LASTEXITCODE -ne 0) { throw "Failed to upgrade pip in .venv311." }
    & $venvPython -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw "Failed to install apps/backend/requirements.txt." }

    if (-not (Test-Path ".env") -and (Test-Path ".env.example")) {
        Copy-Item ".env.example" ".env"
        Write-Host "Created apps/backend/.env from .env.example -- edit it with your local values."
    }

    Write-Host "Backend setup complete."
}
finally {
    Pop-Location
}
