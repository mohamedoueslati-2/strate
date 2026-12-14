$ErrorActionPreference = "Stop"
$runtimeDir = Join-Path $PSScriptRoot ".runtime"
foreach ($name in @("interface","api")) {
    $file = Join-Path $runtimeDir "$name.pid.json"
    if (-not (Test-Path $file)) { continue }
    $record = Get-Content $file -Raw | ConvertFrom-Json
    $process = Get-Process -Id $record.id -ErrorAction SilentlyContinue
    $started = ([datetimeoffset]$record.started).UtcDateTime
    if ($process -and $process.StartTime.ToUniversalTime().Ticks -eq $started.Ticks) {
        # Stop only the process tree recorded by the local launcher.
        & taskkill.exe /PID $process.Id /T /F | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "Impossible d'arreter $name." }
        Write-Host "$name arrete."
    }
    Remove-Item -LiteralPath $file
}
if (Test-Path (Join-Path $runtimeDir "postgres-password")) {
    & (Join-Path $PSScriptRoot ".venv/Scripts/python.exe") (Join-Path $PSScriptRoot "scripts/postgres.py") stop
}
