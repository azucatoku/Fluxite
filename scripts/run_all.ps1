# ─────────────────────────────────────────────────────────────────────────
# 일주일 무인 운영 supervisor — 엣지 + 런너 + scheduler + API 를 한 번에 띄우고
# 죽은 프로세스를 자동 재시작한다. (Prometheus 는 Docker restart:unless-stopped 가
# 담당하므로 여기선 살아있는지만 확인하고 없으면 올린다.)
#
# 사용:
#   .\scripts\run_all.ps1                 # 전부 (엣지·런너·scheduler·API) + 자동 재시작
#   .\scripts\run_all.ps1 -NoApi          # API 제외 (순수 데이터 적재만)
#   .\scripts\run_all.ps1 -CheckIntervalSec 30
#
# 종료: 이 창에서 Ctrl+C  →  자식 프로세스까지 정리하고 끝낸다.
# 로그: logs\<name>.out.log / .err.log,  재시작 이벤트는 logs\supervisor.log,
#       크래시 직전 stderr 는 logs\crashes\ 에 보존.
# ─────────────────────────────────────────────────────────────────────────
param(
    [switch]$NoApi,
    [int]$ApiPort = 8000,
    [int]$CheckIntervalSec = 15
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$Py = "C:\Users\Admin\.conda\envs\vision_project\python.exe"
if (-not (Test-Path $Py)) { Write-Warning "vision_project conda env 없음: $Py"; exit 1 }

# ── Prophet/cmdstan 환경 ────────────────────────────────────────────────────
# conda activate 를 거치지 않고 raw python.exe 로 자식을 띄우므로, conda-forge cmdstan
# 이 필요로 하는 CMDSTAN 환경변수 + Library\bin PATH 를 여기서 직접 세팅한다
# (conda 의 activate.d\cmdstan_activate.ps1 이 하는 일을 대신). 이게 없으면 매일 03시
# Prophet forecast 가 'No CmdStan installation found' 로 실패한다. Start-Process 자식은
# 이 환경을 상속한다.
$EnvRoot = Split-Path -Parent $Py
$LibBin  = Join-Path $EnvRoot "Library\bin"
$CmdStan = Join-Path $LibBin "cmdstan"
if (Test-Path $CmdStan) {
    $env:CMDSTAN = $CmdStan
    $Tbb = Join-Path $CmdStan "stan\lib\stan_math\lib\tbb"
    $env:PATH = "$LibBin;$Tbb;" + $env:PATH
} else {
    Write-Warning "conda cmdstan 미발견($CmdStan) — Prophet forecast 가 실패할 수 있음"
}

# 단일 인스턴스 가드 — 이미 적재 스택이 돌고 있으면(런너 :9100 LISTEN) 중복 기동을
# 막는다. 부팅 자동시작 작업과 수동 실행이 겹치거나, 재로그인으로 작업이 또 발화해도
# 포트 충돌로 크래시-루프가 나지 않게 한다.
if (Get-NetTCPConnection -LocalPort 9100 -State Listen -ErrorAction SilentlyContinue) {
    Write-Warning "이미 적재 스택이 실행 중입니다(:9100 사용 중) — 중복 기동 방지로 종료."
    exit 0
}

$Logs = Join-Path $Root "logs"
$Crash = Join-Path $Logs "crashes"
New-Item -ItemType Directory -Force -Path $Logs, $Crash | Out-Null
$SupLog = Join-Path $Logs "supervisor.log"

function Write-Sup($msg) {
    $line = "{0} {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $msg
    Write-Host $line
    Add-Content -Path $SupLog -Value $line -Encoding utf8
}

# ── cameras.json 읽어 엣지 작업 구성 ──────────────────────────────────────
$cfgPath = Join-Path $Root "config\cameras.json"
if (-not (Test-Path $cfgPath)) { Write-Warning "config\cameras.json 없음"; exit 1 }
$cfg = Get-Content $cfgPath -Raw -Encoding utf8 | ConvertFrom-Json

# 작업 정의: 각 항목 = @{ Name; Args(배열) }
$jobs = @()
foreach ($cam in $cfg.cameras) {
    $origin = $cam.stream_origin
    if (-not $origin) {
        Write-Sup "[warn] $($cam.id): stream_origin 없음 — 엣지 자동 기동 생략(외부 소스로 간주)"
        continue
    }
    $port = 8001
    if ($cam.source -match ':(\d+)/') { $port = [int]$matches[1] }
    $jobs += @{
        Name = "edge_$($cam.id)"
        Args = @("-m", "backend.edge.streamer", "--camera-id", $cam.id,
                 "--source", $origin, "--port", "$port")
        # 살아있지만 hang(프레임 끊김) 한 엣지 감지용. /health 는 마지막 프레임이
        # 30초 이상 끊기면 503 → 프로브 실패 → 강제 재시작.
        HealthUrl = "http://localhost:$port/health"
    }
}
$jobs += @{ Name = "runner";    Args = @("-m", "backend.vision.runner") }
$jobs += @{ Name = "scheduler"; Args = @("-m", "backend.analytics.scheduler") }
if (-not $NoApi) {
    $jobs += @{ Name = "api"; Args = @("-m", "uvicorn", "backend.api.main:app",
                                       "--host", "0.0.0.0", "--port", "$ApiPort")
                HealthUrl = "http://localhost:$ApiPort/api/v2/health" }
}

# ── Prometheus (Docker) 살아있는지 확인, 없으면 올림 ──────────────────────
function Ensure-Prometheus {
    try {
        Invoke-WebRequest "http://localhost:9090/-/healthy" -TimeoutSec 4 -UseBasicParsing | Out-Null
        Write-Sup "[ok] Prometheus 정상"
        return
    } catch {
        Write-Sup "[..] Prometheus 미응답 — docker compose up -d prometheus"
        Push-Location (Join-Path $Root "docker")
        try { docker compose up -d prometheus | Out-Null } finally { Pop-Location }
        Start-Sleep -Seconds 3
    }
}

# ── 프로세스 기동 헬퍼 ─────────────────────────────────────────────────────
function Start-One($job) {
    $out = Join-Path $Logs "$($job.Name).out.log"
    $err = Join-Path $Logs "$($job.Name).err.log"
    return Start-Process -FilePath $Py -ArgumentList $job.Args `
        -WorkingDirectory $Root -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput $out -RedirectStandardError $err
}

# 재시작 직전, 죽은 프로세스의 stderr 를 타임스탬프 붙여 보존
function Archive-Err($name) {
    $err = Join-Path $Logs "$name.err.log"
    if ((Test-Path $err) -and (Get-Item $err).Length -gt 0) {
        $ts = Get-Date -Format "yyyyMMdd_HHmmss"
        Copy-Item $err (Join-Path $Crash "${name}_${ts}.err.log") -ErrorAction SilentlyContinue
    }
}

# ── 기동 ───────────────────────────────────────────────────────────────────
Write-Sup "===== supervisor 시작 (jobs=$($jobs.Name -join ', ')) ====="
Ensure-Prometheus

$procs = @{}
$startedAt = @{}    # 각 자식의 (재)기동 시각 — health 프로브 워밍업 유예 판정
$healthFail = @{}   # 각 자식의 연속 health 실패 횟수

# Start-One + 추적 기록(시각·health 카운터 리셋). 해시는 참조형이라 함수 안 수정이 부모에 반영.
function Launch($job) {
    $procs[$job.Name] = Start-One $job
    $startedAt[$job.Name] = Get-Date
    $healthFail[$job.Name] = 0
    return $procs[$job.Name]
}

# 엣지 먼저 → 잠깐 대기(MJPEG 첫 프레임) → 나머지. (런너는 자가복구라 순서 엄격하진 않음)
$edges = $jobs | Where-Object { $_.Name -like "edge_*" }
$rest  = $jobs | Where-Object { $_.Name -notlike "edge_*" }
foreach ($j in $edges) { Launch $j | Out-Null; Write-Sup "[start] $($j.Name) pid=$($procs[$j.Name].Id)" }
if ($edges) { Start-Sleep -Seconds 5 }
foreach ($j in $rest)  { Launch $j | Out-Null; Write-Sup "[start] $($j.Name) pid=$($procs[$j.Name].Id)"; Start-Sleep -Milliseconds 800 }

Write-Host ""
Write-Sup "전체 기동 완료 — 자동 재시작 감시 시작 (점검 ${CheckIntervalSec}s)"
Write-Host "  로그      : $Logs"
Write-Host "  대시보드  : http://localhost:5173 (frontend, 별도 npm run dev)"
Write-Host "  API       : http://localhost:$ApiPort/docs"
Write-Host "  종료      : 이 창에서 Ctrl+C"
Write-Host ""

# ── 감시 루프 ──────────────────────────────────────────────────────────────
$HealthGraceSec = 45   # (재)기동 후 이 시간 동안 health 프로브 생략 (엣지 첫 프레임 워밍업)
$HealthMaxFail  = 3    # health 연속 실패 N회면 hang 으로 보고 강제 재시작
try {
    while ($true) {
        Start-Sleep -Seconds $CheckIntervalSec
        foreach ($j in $jobs) {
            $p = $procs[$j.Name]
            # 1) 죽은 프로세스 재시작
            if ($null -eq $p -or $p.HasExited) {
                $code = if ($p) { $p.ExitCode } else { "n/a" }
                Write-Sup "[restart] $($j.Name) 종료(exit=$code) — 재시작"
                Archive-Err $j.Name
                Launch $j | Out-Null
                continue
            }
            # 2) 살아있지만 hang 한 자식 감지 (HealthUrl 있는 엣지·API).
            #    워밍업 유예 후, health 가 연속 $HealthMaxFail 회 실패하면 강제 재시작.
            #    (엣지 /health 는 프레임 30s+ 끊기면 503 → 프로브 실패)
            if ($j.HealthUrl -and ((New-TimeSpan -Start $startedAt[$j.Name] -End (Get-Date)).TotalSeconds -gt $HealthGraceSec)) {
                $ok = $false
                try { $ok = ((Invoke-WebRequest $j.HealthUrl -TimeoutSec 3 -UseBasicParsing).StatusCode -eq 200) } catch { $ok = $false }
                if ($ok) {
                    $healthFail[$j.Name] = 0
                } else {
                    $healthFail[$j.Name]++
                    if ($healthFail[$j.Name] -ge $HealthMaxFail) {
                        Write-Sup "[restart] $($j.Name) health 연속 $($healthFail[$j.Name])회 실패(hang 의심) — 강제 재시작"
                        Archive-Err $j.Name
                        try { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue } catch {}
                        Launch $j | Out-Null
                    }
                }
            }
        }
        # 매 점검마다 Prometheus 도 가볍게 확인(컨테이너가 죽어 있으면 복구)
        Ensure-Prometheus
    }
}
finally {
    Write-Sup "===== supervisor 종료 — 자식 프로세스 정리 ====="
    foreach ($name in $procs.Keys) {
        $p = $procs[$name]
        if ($p -and -not $p.HasExited) {
            try { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue } catch {}
            Write-Sup "[stop] $name pid=$($p.Id)"
        }
    }
}
