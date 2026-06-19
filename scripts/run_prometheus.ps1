# Prometheus 컨테이너 실행/중지 래퍼 (Docker compose).
#
# 사용:
#   .\scripts\run_prometheus.ps1            # up -d
#   .\scripts\run_prometheus.ps1 -Down      # down
#   .\scripts\run_prometheus.ps1 -Logs      # 컨테이너 로그 follow
#   .\scripts\run_prometheus.ps1 -Restart   # 설정 변경 후 reload

param(
    [switch]$Down,
    [switch]$Logs,
    [switch]$Restart
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location (Join-Path $Root "docker")

if ($Down) {
    docker compose down
    exit $LASTEXITCODE
}

if ($Restart) {
    docker compose restart prometheus
    exit $LASTEXITCODE
}

if ($Logs) {
    docker compose logs -f prometheus
    exit $LASTEXITCODE
}

docker compose up -d prometheus
Write-Host ""
Write-Host "Prometheus UI       : http://localhost:9090"
Write-Host "Targets             : http://localhost:9090/api/v1/targets"
Write-Host "Stop                : .\scripts\run_prometheus.ps1 -Down"
