# AETHER portable launcher (Windows-first, no installation paths required).
# Starts the embedded FastAPI + SQLite semantic engine, serves the built
# frontend from a single local process, then opens the workspace.
#
#   powershell -ExecutionPolicy Bypass -File scripts\run-aether.ps1
#
# Optional switches:
#   -Port 8765        port for the embedded engine
#   -Build            force a frontend rebuild
#   -NoBrowser        do not open a browser tab

param(
    [int]$Port = 8765,
    [switch]$Build,
    [switch]$NoBrowser
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$Dist = Join-Path $Root 'app\dist\index.html'

function Write-Stage($msg) { Write-Host "[aether] $msg" -ForegroundColor Cyan }

# --- frontend artifact -------------------------------------------------------
if ($Build -or -not (Test-Path $Dist)) {
    if (Test-Path (Join-Path $Root 'app\node_modules')) {
        Write-Stage 'building frontend bundle...'
        Push-Location (Join-Path $Root 'app')
        try { npm run build | Out-Null } finally { Pop-Location }
    } else {
        Write-Stage 'app\node_modules missing - run "npm install" inside app\ first (one-time, online).'
    }
}

if (-not (Test-Path $Dist)) {
    Write-Stage 'no built frontend found; falling back to the Vite dev server is recommended.'
}

# --- embedded engine ---------------------------------------------------------
$env:AETHER_PORT = "$Port"
$env:AETHER_DATA_DIR = Join-Path $Root 'data'
$env:PYTHONUNBUFFERED = '1'

Write-Stage "starting embedded semantic engine on http://127.0.0.1:$Port"
$python = if (Get-Command py -ErrorAction SilentlyContinue) { 'py' } else { 'python' }

$proc = Start-Process -FilePath $python -ArgumentList '-m', 'server' `
    -WorkingDirectory $Root -PassThru -NoNewWindow

# --- wait for health ---------------------------------------------------------
$health = "http://127.0.0.1:$Port/api/health"
$ok = $false
for ($i = 0; $i -lt 60; $i++) {
    Start-Sleep -Milliseconds 500
    if ($proc.HasExited) { break }
    try {
        $r = Invoke-RestMethod -Uri $health -TimeoutSec 2
        if ($r.ok) { $ok = $true; break }
    } catch { }
}

if (-not $ok) {
    Write-Stage 'engine did not become healthy. Is FastAPI installed? (pip install fastapi uvicorn)'
    if (-not $proc.HasExited) { Stop-Process -Id $proc.Id -Force }
    exit 1
}

Write-Stage "engine ready - storage: $($r.storage_path) - primitives: $($r.primitives -join ', ')"

if (-not $NoBrowser) {
    Start-Process "http://127.0.0.1:$Port"
}

Write-Stage 'running. Press Ctrl+C to shut down the universe.'
try {
    Wait-Process -Id $proc.Id
} finally {
    if (-not $proc.HasExited) { Stop-Process -Id $proc.Id -Force }
}
