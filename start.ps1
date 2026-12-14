[CmdletBinding()]
param([switch]$Production)
$ErrorActionPreference = "Stop"
$projectRoot = $PSScriptRoot
$runtimeDir = Join-Path $projectRoot ".runtime"
$backendDir = Join-Path $projectRoot "backend"
$frontendDir = Join-Path $projectRoot "frontend"
$pythonExe = Join-Path $projectRoot ".venv/Scripts/python.exe"
New-Item -ItemType Directory -Force -Path $runtimeDir | Out-Null

function Invoke-Checked {
    param([string]$Executable, [string[]]$Arguments)
    & $Executable @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Commande en echec ($LASTEXITCODE) : $Executable" }
}

function Test-LocalService {
    param([string]$Url, [string]$Marker)
    try {
        $response = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 5
        return $response.StatusCode -eq 200 -and $response.Content -match $Marker
    } catch { return $false }
}

function Start-LocalService {
    param([string]$Name, [string]$Exe, [string[]]$Arguments, [string]$Directory,
          [int]$Port, [string]$Url, [string]$Marker)
    if (Test-LocalService $Url $Marker) { Write-Host "$Name deja disponible."; return }
    $listener = Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue
    if ($listener) { throw "Le port $Port est deja utilise. Le service existant a ete conserve." }
    $stdout = Join-Path $runtimeDir "$Name.out.log"
    $stderr = Join-Path $runtimeDir "$Name.err.log"
    $process = Start-Process -FilePath $Exe -ArgumentList $Arguments -WorkingDirectory $Directory -WindowStyle Hidden -PassThru -RedirectStandardOutput $stdout -RedirectStandardError $stderr
    @{id=$process.Id; started=$process.StartTime.ToUniversalTime().ToString("o")} | ConvertTo-Json | Set-Content (Join-Path $runtimeDir "$Name.pid.json")
    $deadline = (Get-Date).AddMinutes(3)
    do {
        if (Test-LocalService $Url $Marker) { Write-Host "$Name disponible."; return }
        $process.Refresh()
        if ($process.HasExited) { throw "Echec de $Name. Consultez $stderr." }
        Start-Sleep -Seconds 1
    } while ((Get-Date) -lt $deadline)
    throw "$Name prend du temps a demarrer. Consultez $stderr et $stdout."
}

if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue) -or -not (Get-Command ffprobe -ErrorAction SilentlyContinue)) {
    throw "FFmpeg et ffprobe sont requis. Installez FFmpeg puis rouvrez PowerShell."
}
$newEnvironment = -not (Test-Path $pythonExe)
if ($newEnvironment) {
    if (Get-Command py -ErrorAction SilentlyContinue) {
        Invoke-Checked "py" @("-3.12","-m","venv",(Join-Path $projectRoot ".venv"))
    } else {
        Invoke-Checked "python" @("-m","venv",(Join-Path $projectRoot ".venv"))
    }
}
$requirements = Join-Path $backendDir "requirements.txt"
$hashFile = Join-Path $runtimeDir "requirements.sha"
$hash = (Get-FileHash $requirements).Hash
if ($newEnvironment -or -not (Test-Path $hashFile) -or (Get-Content $hashFile -Raw).Trim() -ne $hash) {
    Invoke-Checked $pythonExe @("-m","pip","install","--timeout","120","--disable-pip-version-check","-r",$requirements)
    Set-Content $hashFile $hash
}
Invoke-Checked $pythonExe @((Join-Path $projectRoot "scripts/postgres.py"))
$nodeExe = (Get-Command node -ErrorAction Stop).Source
$env:PYTHONUTF8 = "1"
Push-Location $frontendDir
try {
    $lockHash = (Get-FileHash package-lock.json).Hash
    $modulesHash = Join-Path $runtimeDir "node-modules.sha"
    if (-not (Test-Path node_modules/vite/bin/vite.js) -or -not (Test-Path $modulesHash) -or (Get-Content $modulesHash -Raw).Trim() -ne $lockHash) {
        Invoke-Checked "npm.cmd" @("ci","--no-audit","--no-fund")
        Set-Content $modulesHash $lockHash
    }
    if ($Production -and -not (Test-LocalService "http://127.0.0.1:3010" "Strate")) {
        Invoke-Checked "npm.cmd" @("run","build")
    }
} finally { Pop-Location }
Start-LocalService "api" $pythonExe @("-m","uvicorn","atelier.main:app","--host","127.0.0.1","--port","8010") $backendDir 8010 "http://127.0.0.1:8010/api/health" "strate"
$viteArgs = @("node_modules/vite/bin/vite.js")
if ($Production) { $viteArgs += "preview" }
Start-LocalService "interface" $nodeExe $viteArgs $frontendDir 3010 "http://127.0.0.1:3010" "Strate"
Write-Host "Strate : http://127.0.0.1:3010"
Write-Host "API : http://127.0.0.1:8010/docs"
Write-Host "MCP : http://127.0.0.1:8010/mcp/"
