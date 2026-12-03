param(
    [double]$Confidence = 0.25,
    [ValidateSet('all', 'vehicles', 'motorcycle')]
    [string]$Classes = 'vehicles',
    [string]$OutputDir = (Join-Path $PSScriptRoot 'outputs\lesson-01')
)

$ErrorActionPreference = 'Stop'
$pythonPath = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonPath)) {
    & py -3.12 -m venv (Join-Path $PSScriptRoot '.venv')
    if ($LASTEXITCODE -ne 0) { throw 'Could not create the Python 3.12 environment.' }
}

& $pythonPath -m pip install -r (Join-Path $PSScriptRoot 'requirements.txt')
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed. Check the connection and rerun the pip command in README.' }

& $pythonPath (Join-Path $PSScriptRoot 'detect.py') --confidence $Confidence --classes $Classes --output-dir $OutputDir
if ($LASTEXITCODE -ne 0) { throw 'Detection failed. See the error above.' }
