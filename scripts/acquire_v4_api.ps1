param(
    [string]$SnapshotId = ("v4-" + (Get-Date -Format "yyyy-MM-dd")),
    [string]$PythonExe = ".\.venv\Scripts\python.exe",
    [string]$OutputRoot = "data/raw/snapshots",
    [string]$CacheRoot = "data/cache/v4_acquisition",
    [switch]$VerifyOnly
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path -LiteralPath $PythonExe)) {
    throw "Python executable not found: $PythonExe"
}

$indexPath = Join-Path $OutputRoot $SnapshotId
$indexPath = Join-Path $indexPath "snapshot-index.json"

if ($VerifyOnly) {
    & $PythonExe -m grid_stress_test.cli verify-snapshot $indexPath
    exit $LASTEXITCODE
}

Write-Host "Starting or resuming V4 API acquisition for $SnapshotId"
Write-Host "If the process is interrupted, rerun this same script with the same snapshot id."

& $PythonExe -m grid_stress_test.cli acquire-v4 --all --snapshot-id $SnapshotId --output-root $OutputRoot --cache-root $CacheRoot

if ($LASTEXITCODE -ne 0) {
    Write-Host "Acquisition stopped before completion. The partial snapshot remains reusable."
    Write-Host "Resume with: .\scripts\acquire_v4_api.ps1 -SnapshotId $SnapshotId"
    exit $LASTEXITCODE
}

Write-Host "Acquisition completed. Verifying immutable snapshot..."
& $PythonExe -m grid_stress_test.cli verify-snapshot $indexPath
exit $LASTEXITCODE
