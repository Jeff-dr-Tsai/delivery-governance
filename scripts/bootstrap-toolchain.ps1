param([string]$Destination = (Join-Path $PSScriptRoot '../.tools'))
$ErrorActionPreference = 'Stop'
$version = '4.36.0'
$archiveHash = '5af5f955df6cfe37082d71c56c7d47fe620faa9f59e14b917b43976c08dc676b'
$url = "https://github.com/leanprover/lean4/releases/download/v$version/lean-$version-windows.zip"
$directory = [IO.Path]::GetFullPath($Destination)
$null = New-Item -ItemType Directory -Path $directory -Force
$archive = Join-Path $directory "lean-$version-windows.zip"
$install = Join-Path $directory "lean-$version-windows"
if (-not (Test-Path -LiteralPath $archive)) {
    Invoke-WebRequest -Uri $url -OutFile $archive
}
$actual = (Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash.ToLowerInvariant()
if ($actual -ne $archiveHash) { throw "Lean archive SHA256 mismatch: $actual" }
if (-not (Test-Path -LiteralPath $install)) {
    Expand-Archive -LiteralPath $archive -DestinationPath $directory
}
& (Join-Path $install 'bin/lean.exe') --version
if ($LASTEXITCODE -ne 0) { throw 'Lean version check failed' }
& (Join-Path $install 'bin/lake.exe') --version
if ($LASTEXITCODE -ne 0) { throw 'Lake version check failed' }
Write-Output "Toolchain directory: $install"
