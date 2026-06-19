# FastAPI v2 분석 API 실행 래퍼 — :8000
# 사용: .\scripts\run_api.ps1
#       .\scripts\run_api.ps1 -Port 8080
param(
    [int]$Port = 8000,
    [string]$BindHost = "0.0.0.0"
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

if (-not (Test-Path (Join-Path $Root ".env"))) {
    Write-Warning ".env 파일이 없습니다. .env.example을 복사해 DB_PASS를 설정하세요."
    Write-Host    "  Copy-Item .env.example .env"
    exit 1
}

uvicorn backend.api.main:app --host $BindHost --port $Port --reload
