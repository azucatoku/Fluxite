# 엣지 스트리머 실행 래퍼 — YouTube/RTSP/USB 소스를 MJPEG over HTTP 로 노출
#
# 사용:
#   .\scripts\run_edge.ps1 -CameraId intersection_01 -Source "https://www.youtube.com/watch?v=6dp-bvQ7RWo" -Port 8001
#   .\scripts\run_edge.ps1 -CameraId intersection_02 -Source 0 -Port 8002
#
# 다른 터미널에서 실행해 메인 노드를 시뮬레이션.

param(
    [Parameter(Mandatory=$true)][string]$CameraId,
    [Parameter(Mandatory=$true)][string]$Source,
    [int]$Port = 8001,
    [string]$BindHost = "0.0.0.0"
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$Py = "C:\Users\Admin\.conda\envs\vision_project\python.exe"
if (-not (Test-Path $Py)) {
    Write-Warning "vision_project conda env 없음: $Py"
    exit 1
}

& $Py -m backend.edge.streamer `
    --camera-id $CameraId `
    --source $Source `
    --port $Port `
    --host $BindHost
