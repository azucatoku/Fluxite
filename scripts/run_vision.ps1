# 비전 런너 실행 래퍼 — cameras.json 의 모든 카메라를 :metrics_port/metrics 로 노출
# 사용:
#   .\scripts\run_vision.ps1
#   .\scripts\run_vision.ps1 -MaxSeconds 60
#   .\scripts\run_vision.ps1 -Only intersection_01
#
# vision_project conda env 의 python.exe 를 직접 호출하여 환경 활성화 문제 회피.

param(
    [int]$MaxSeconds = 0,
    [string]$Only = ""
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$Py = "C:\Users\Admin\.conda\envs\vision_project\python.exe"
if (-not (Test-Path $Py)) {
    Write-Warning "vision_project conda env 가 없습니다: $Py"
    Write-Host    "  conda create -n vision_project python=3.12 -y"
    exit 1
}

$Cameras = Join-Path $Root "config\cameras.json"
$Legacy  = Join-Path $Root "config.json"
if (-not (Test-Path $Cameras) -and -not (Test-Path $Legacy)) {
    Write-Warning "config/cameras.json 또는 config.json 이 없습니다. setup 먼저 실행:"
    Write-Host    "  & '$Py' -m backend.vision.tools.setup"
    exit 1
}

$ArgList = @("-m", "backend.vision.runner", "--max_seconds", $MaxSeconds)
if ($Only) { $ArgList += @("--only", $Only) }

& $Py @ArgList
