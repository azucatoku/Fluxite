# Prometheus → PostgreSQL ETL 수동 실행 래퍼
# (정기 적재는 scheduler 가 매분 자동 수행 — 이 스크립트는 수동 backfill/점검용)
#
# 사용:
#   .\scripts\run_archiver.ps1                  # 최근 60분 backfill (분 단위)
#   .\scripts\run_archiver.ps1 -Backfill 1440   # 최근 24시간 backfill
#   .\scripts\run_archiver.ps1 -DryRun          # INSERT 없이 출력만
#   .\scripts\run_archiver.ps1 -Once            # 직전 1분만 적재
#   .\scripts\run_archiver.ps1 -Once -CameraId intersection_01
param(
    [switch]$DryRun,
    [int]$Backfill = 60,
    [switch]$Once,
    [string]$CameraId = ""
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$Py = "C:\Users\Admin\.conda\envs\vision_project\python.exe"
if (-not (Test-Path $Py)) { Write-Warning "vision_project conda env 없음: $Py"; exit 1 }

# archiver CLI 는 --backfill / --dry-run / --camera-id 만 받는다.
# (--backfill 사용 시 cameras.json 의 모든 카메라를 대상으로 하므로 --camera-id 는
#  -Once 단발 적재에만 의미가 있다.)
$cliArgs = @()
if (-not $Once -and $Backfill -gt 0) { $cliArgs += @("--backfill", $Backfill) }
if ($DryRun)    { $cliArgs += "--dry-run" }
if ($CameraId)  { $cliArgs += @("--camera-id", $CameraId) }

& $Py -m backend.analytics.etl.archiver @cliArgs
