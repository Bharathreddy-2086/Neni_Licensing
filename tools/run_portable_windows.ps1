param(
    [string[]]$EstateRoot,
    [int]$Port = 8080,
    [string]$BindAddress = "127.0.0.1"
)

$ErrorActionPreference = 'Stop'
$loopbackAddresses = @('127.0.0.1', '::1', 'localhost')
if ($env:OMES_DEV_FULL_ACCESS -eq '1' -and $BindAddress -notin $loopbackAddresses) {
    throw 'OMES_DEV_FULL_ACCESS is only allowed when BindAddress is localhost, 127.0.0.1, or ::1.'
}
if (-not $env:OMES_ENV) {
    $env:OMES_ENV = 'production'
}
$env:OMES_BIND_ADDRESS = $BindAddress
$packageRoot = Split-Path $PSScriptRoot -Parent
$appRoot = Join-Path $packageRoot 'app'
$python = Join-Path $packageRoot 'runtime\python\python.exe'
$javaBin = Join-Path $packageRoot 'runtime\java\bin'

if (-not (Test-Path $python)) { throw "Bundled Python runtime is missing: $python" }
if (-not (Test-Path (Join-Path $javaBin 'java.exe'))) { throw "Bundled Java runtime is missing: $javaBin" }
if (-not $EstateRoot -or $EstateRoot.Count -eq 0) {
    $EstateRoot = @((Join-Path $appRoot 'sample_estate'))
}

$roots = @()
foreach ($value in $EstateRoot) {
    $resolved = Resolve-Path -LiteralPath $value -ErrorAction Stop
    if (-not (Test-Path -LiteralPath $resolved.Path -PathType Container)) {
        throw "Estate root must be a directory: $value"
    }
    $roots += $resolved.Path
}

$rootList = $roots -join [IO.Path]::PathSeparator
$env:OMES_ALLOWED_ESTATE_ROOTS = $rootList
$env:OMES_AUTO_DISCOVER_ROOTS = $rootList
$env:OMES_FRONTEND_DIST = Join-Path $appRoot 'frontend\dist'
$env:PATH = "$javaBin;$env:PATH"

Set-Location $appRoot
Write-Host "Starting OMES and scanning: $($roots -join ', ')"
Write-Host "Open http://127.0.0.1:$Port/"
& $python -m uvicorn review.api:app --app-dir $appRoot --host $BindAddress --port $Port
if ($LASTEXITCODE -ne 0) { throw "OMES exited with code $LASTEXITCODE" }