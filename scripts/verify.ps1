# PowerShell 7 entry point. All acceptance logic is shared with verify.sh.
$ErrorActionPreference = 'Stop'
if ($PSVersionTable.PSVersion.Major -lt 7) {
    throw 'PowerShell 7 or newer is required.'
}
$projectRoot = Split-Path -Parent $PSScriptRoot
$pythonPath = if ($env:DELIVERY_PYTHON) { $env:DELIVERY_PYTHON } else {
    Join-Path $projectRoot '.venv\Scripts\python.exe'
}
if (-not (Test-Path -LiteralPath $pythonPath)) {
    throw 'Verification Python is missing. Create the project .venv and install requirements-verification.txt, or set DELIVERY_PYTHON.'
}
& $pythonPath (Join-Path $PSScriptRoot 'verify.py') @args
exit $LASTEXITCODE
