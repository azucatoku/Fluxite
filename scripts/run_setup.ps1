# 카메라 라인·파라미터 인터랙티브 설정 도구
# 사용: .\scripts\run_setup.ps1
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

python -m backend.vision.tools.setup @args
