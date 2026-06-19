# Fluxite — DB 샘플 데이터 (analytics 스냅샷)

라이브 PostgreSQL(`traffic_monitor`)의 **분석 데이터 백업**. 나중에 새 DB 로 복원해
바로 실험·개발에 쓰기 위한 복원 지점.

## 무엇이 들었나
- `traffic_monitor_sample_<날짜>.dump` — `pg_dump` 커스텀 포맷(압축, `pg_restore` 로 복원).
- 기간: **2026-06-10 ~ 2026-06-19 (~9.7일)**, 카메라 2대(도쿄 신주쿠 / 히로시마 혼도리).
- 행 수(대략): traffic_snapshots **27.2K** · vehicle_flows **20.3K** · weather_snapshots **1.9K**
  · ml_predictions 220 · model_backtests 32 · anomaly_logs 41.
- **PII 없음**: `auth` 스키마는 **테이블 구조만 포함하고 사용자 데이터(이메일 등)는 제외**(`--exclude-table-data='auth.*'`). 공유해도 안전.
- **전체 스키마 포함** → 복원 시 `alembic upgrade head` 불필요(덤프가 테이블까지 생성).

## 복원 (PostgreSQL 18 클라이언트 필요)

### 가장 쉬운 방법 — `restore.ps1`
```powershell
# 이 폴더에서. 기본 대상 DB = fluxite_sample
.\restore.ps1                      # 새로 생성
.\restore.ps1 -TargetDb my_test    # 다른 이름
.\restore.ps1 -Force               # 대상 DB 가 이미 있으면 재생성
```
복원한 데이터로 앱을 돌리려면 `.env` 의 `DB_NAME` 을 그 DB 이름으로 바꾸고 `run_all.ps1` 재시작.

### 수동
```powershell
$bin = "C:\Program Files\PostgreSQL\18\bin"
& "$bin\createdb.exe" -U postgres fluxite_sample
& "$bin\pg_restore.exe" -U postgres -d fluxite_sample .\traffic_monitor_sample_2026-06-19.dump
```

## 주의
- **라이브 `traffic_monitor` 로 복원하지 말 것** — 돌고 있는 적재 데이터를 덮어쓴다. 항상 새/스크래치 DB 로. (`restore.ps1` 은 이 이름으로의 복원을 막아둠.)
- 이 폴더는 **리포에 포함되는 큐레이션 샘플**(PII 없음 — 공개 리포에도 들어감). 리포가 비대해지지 않게 덤프는 작게 유지.
