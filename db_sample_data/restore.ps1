<#
  Fluxite 샘플 데이터 복원 — 이 폴더의 최신 .dump 를 새 DB 로 올린다.
  PostgreSQL 18 클라이언트(pg_restore) 필요. 접속정보는 프로젝트 .env 에서 읽음.

  사용:
    .\restore.ps1                         # 대상 DB = fluxite_sample (있으면 중단)
    .\restore.ps1 -TargetDb my_test
    .\restore.ps1 -Force                  # 대상 DB 가 이미 있으면 재생성
    .\restore.ps1 -DumpFile .\traffic_monitor_sample_2026-06-18.dump

  안전장치: 라이브 DB(traffic_monitor)로는 복원하지 않는다(돌고 있는 적재 덮어쓰기 방지).
#>
param(
  [string]$TargetDb = "fluxite_sample",
  [string]$DumpFile,
  [switch]$Force
)
$ErrorActionPreference = "Stop"
$env:PGCLIENTENCODING = "UTF8"

if ($TargetDb -eq "traffic_monitor") {
  throw "라이브 DB(traffic_monitor)로는 복원 금지 — 새 DB 이름(-TargetDb)을 쓰세요."
}

# PostgreSQL 클라이언트 위치 (최신 버전 bin)
$bin = (Get-ChildItem "C:\Program Files\PostgreSQL\*\bin\pg_restore.exe" -ErrorAction SilentlyContinue |
        Sort-Object FullName -Descending | Select-Object -First 1).DirectoryName
if (-not $bin) { throw "pg_restore 를 못 찾음 — PostgreSQL 클라이언트를 설치하거나 PATH 에 추가하세요." }

# 복원할 덤프 (미지정 시 이 폴더의 최신 .dump)
if (-not $DumpFile) {
  $DumpFile = (Get-ChildItem (Join-Path $PSScriptRoot "*.dump") |
               Sort-Object Name -Descending | Select-Object -First 1).FullName
}
if (-not $DumpFile -or -not (Test-Path $DumpFile)) { throw "복원할 .dump 파일이 없습니다." }

# 접속정보 — 프로젝트 루트 .env
$root = Split-Path -Parent $PSScriptRoot
$envPath = Join-Path $root ".env"
$envmap = @{}
if (Test-Path $envPath) {
  Get-Content $envPath | ForEach-Object {
    if ($_ -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$') { $envmap[$matches[1]] = $matches[2].Trim() }
  }
}
$H = if ($envmap['DB_HOST']) { $envmap['DB_HOST'] } else { '127.0.0.1' }
$P = if ($envmap['DB_PORT']) { $envmap['DB_PORT'] } else { '5432' }
$U = if ($envmap['DB_USER']) { $envmap['DB_USER'] } else { 'postgres' }
if ($envmap['DB_PASS']) { $env:PGPASSWORD = $envmap['DB_PASS'] }

Write-Host "복원: $(Split-Path -Leaf $DumpFile)  ->  DB '$TargetDb' ($U@${H}:$P)"

# 대상 DB 존재 여부
$exists = (& "$bin\psql.exe" -h $H -p $P -U $U -d postgres -t -A -c "SELECT 1 FROM pg_database WHERE datname='$TargetDb'")
if ($exists -eq "1") {
  if (-not $Force) { throw "DB '$TargetDb' 가 이미 있습니다. -Force 로 재생성하거나 다른 -TargetDb 를 쓰세요." }
  & "$bin\psql.exe" -h $H -p $P -U $U -d postgres -c "DROP DATABASE $TargetDb WITH (FORCE);"
}
& "$bin\psql.exe" -h $H -p $P -U $U -d postgres -c "CREATE DATABASE $TargetDb;"
& "$bin\pg_restore.exe" -h $H -p $P -U $U -d $TargetDb $DumpFile

Write-Host "복원 완료. 행 수:"
& "$bin\psql.exe" -h $H -p $P -U $U -d $TargetDb -c "SELECT 'traffic_snapshots' AS tbl, count(*) FROM traffic_snapshots UNION ALL SELECT 'vehicle_flows', count(*) FROM vehicle_flows UNION ALL SELECT 'weather_snapshots', count(*) FROM weather_snapshots ORDER BY tbl"
$env:PGPASSWORD = $null
Write-Host "이 데이터로 앱을 돌리려면 .env 의 DB_NAME 을 '$TargetDb' 로 바꾸고 재시작하세요."
