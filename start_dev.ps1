<#
.SYNOPSIS
    Launches the local CSRseVikaas development stack:
      1. PostgreSQL 16.16 (127.0.0.1:5432)
      2. FastAPI backend  (http://127.0.0.1:8000, with --reload)
      3. Vite frontend    (http://localhost:5173)
#>

$ErrorActionPreference = "Stop"

$repoRoot    = Split-Path -Parent $MyInvocation.MyCommand.Path
$backendDir  = Join-Path $repoRoot "backend"
$frontendDir = Join-Path $repoRoot "frontend"
$pgScratch   = "C:\Users\Suryansh Singh\.gemini\antigravity\brain\5e9d8453-2474-41ce-804c-930404e7e2c1\scratch"
$pgBin       = Join-Path $pgScratch "pgsql\bin"
$pgData      = Join-Path $pgScratch "pgdata"
$pgIsReady   = Join-Path $pgBin "pg_isready.exe"
$postgresExe = Join-Path $pgBin "postgres.exe"
$venvPython  = Join-Path $backendDir ".venv\Scripts\python.exe"
$venvAlembic = Join-Path $backendDir ".venv\Scripts\alembic.exe"

Write-Host "=== Starting CSRseVikaas Local Dev Stack ===" -ForegroundColor Cyan

# 1. PostgreSQL 16.16 on 127.0.0.1:5432
$pgAlreadyUp = $false
if (Test-Path $pgIsReady) {
    & $pgIsReady -h 127.0.0.1 -p 5432 -U postgres *> $null
    if ($LASTEXITCODE -eq 0) {
        $pgAlreadyUp = $true
    }
}

if ($pgAlreadyUp) {
    Write-Host "[1/3] PostgreSQL 16 is already running on 127.0.0.1:5432." -ForegroundColor Green
} else {
    if (-not (Test-Path $postgresExe)) {
        throw "Local PostgreSQL binary not found at $postgresExe"
    }
    $pidFile = Join-Path $pgData "postmaster.pid"
    if (Test-Path $pidFile) {
        $oldPid = (Get-Content $pidFile -First 1) -as [int]
        if ($oldPid -and -not (Get-Process -Id $oldPid -ErrorAction SilentlyContinue)) {
            Remove-Item $pidFile -Force
        }
    }

    Write-Host "[1/3] Launching PostgreSQL 16.16 on 127.0.0.1:5432..." -ForegroundColor Yellow
    Start-Process -FilePath "powershell.exe" `
        -ArgumentList "-NoExit", "-Command", "& `"$postgresExe`" -D `"$pgData`" -p 5432" `
        -WindowStyle Normal | Out-Null

    $ready = $false
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep -Milliseconds 500
        & $pgIsReady -h 127.0.0.1 -p 5432 -U postgres *> $null
        if ($LASTEXITCODE -eq 0) {
            $ready = $true
            break
        }
    }
    if (-not $ready) {
        throw "PostgreSQL failed to become ready on 127.0.0.1:5432"
    }
    Write-Host "[1/3] PostgreSQL 16 is ready." -ForegroundColor Green
}

# Ensure migrations and idempotent seed are up to date
Push-Location $backendDir
try {
    & $venvAlembic upgrade head
    if ($LASTEXITCODE -ne 0) { throw "alembic upgrade head failed" }
    & $venvPython seed.py
    if ($LASTEXITCODE -ne 0) { throw "seed.py failed" }
} finally {
    Pop-Location
}

# 2. FastAPI backend with --reload
Write-Host "[2/3] Launching FastAPI backend on http://127.0.0.1:8000 (--reload)..." -ForegroundColor Yellow
Start-Process -FilePath "powershell.exe" `
    -ArgumentList "-NoExit", "-Command", "Set-Location `"$backendDir`"; & `"$venvPython`" -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000" `
    -WindowStyle Normal | Out-Null

# 3. Vite frontend dev server on http://localhost:5173
Write-Host "[3/3] Launching Vite frontend on http://localhost:5173..." -ForegroundColor Yellow
Start-Process -FilePath "powershell.exe" `
    -ArgumentList "-NoExit", "-Command", "Set-Location `"$frontendDir`"; npm run dev" `
    -WindowStyle Normal | Out-Null

# Wait and verify HTTP readiness
$ProgressPreference = "SilentlyContinue"
$backendOk = $false
for ($i = 0; $i -lt 20; $i++) {
    Start-Sleep -Milliseconds 500
    try {
        $resp = Invoke-RestMethod -Uri "http://127.0.0.1:8000/health" -TimeoutSec 2
        if ($resp.status -eq "ok") {
            $backendOk = $true
            break
        }
    } catch {}
}

$frontendOk = $false
for ($i = 0; $i -lt 20; $i++) {
    Start-Sleep -Milliseconds 500
    try {
        $resp = Invoke-WebRequest -Uri "http://localhost:5173" -UseBasicParsing -TimeoutSec 2
        if ($resp.StatusCode -eq 200) {
            $frontendOk = $true
            break
        }
    } catch {}
}

Write-Host ""
Write-Host "Backend  (http://127.0.0.1:8000/health): $(if ($backendOk) { 'OK' } else { 'PENDING' })" -ForegroundColor $(if ($backendOk) { 'Green' } else { 'Red' })
Write-Host "API Docs (http://127.0.0.1:8000/docs)"
Write-Host "Frontend (http://localhost:5173):        $(if ($frontendOk) { 'OK' } else { 'PENDING' })" -ForegroundColor $(if ($frontendOk) { 'Green' } else { 'Red' })
