# 관리 기능(내 계정·DB·모델) + 다각도 리뷰 기록 — 2026-06-09

> 이 세션에서 추가된 master 관리 표면 + 내 계정(self-service) + 데이터가용성/유입유출 보정 + UX 개선의
> 구현·리뷰·보안검토 요약. 진실의 원천 = 코드. 활성화엔 **API 재시작** 필요(마이그레이션은 이미 적용됨).

## 1. 추가/변경 요약 (커밋)
- `5ee5edd` UX 6종: 카메라상세 유입/유출 박스, 분석 시간대 유입/유출 차트(+백엔드 `GET /analytics/hourly-in-out`),
  Models 레이아웃 재균형, dep-free 토스트, 선그리기 캔버스 라벨, OD 카메라 프리뷰(정지/라이브).
- `3d7cd6e` 데이터가용성 뱃지를 백테스트 실제 기준(10분 그리드 > min_points+test_steps)과 일치.
- `3576be0` 내 계정 + DB 관리 + 모델 관리 + 헤더 정리.
- `581d18e` 멀티에이전트 리뷰 후속 19건(락·트랜잭션·마지막마스터·견고성).
- (이 문서 커밋) 보안 사인오프 후속: Prometheus 셀렉터 인젝션 차단(camera_id 화이트리스트).

## 2. 신규 API (모두 `/api/v2`)
**내 계정 (로그인 필수, master 아님)** — `routers/auth.py`
- `GET /auth/account` → 프로필+권한+(viewer)배정사이트+requested_role
- `POST /auth/account/request-role {requested_role|null}` → 현재보다 높은 역할만(검증), null=취소. **requested_role 컬럼에만 기록 — 실제 권한 승격 경로 없음**(master 가 users PUT 로 승인).
- `DELETE /auth/account` → 본인 탈퇴(마지막 마스터 차단)

**DB 관리 (master 전용, 정형 작업만)** — `routers/admin_db.py`
- `GET /admin/db/status` → 부지·카메라별 행수·최신ts + **고아 감지**(config 없는 camera_id) + Prometheus 상태
- `POST /admin/db/remove-camera {camera_id, confirm}` → 활성=데이터+Prometheus 삭제 후 config 제거 / 고아=데이터만. confirm==camera_id. 마지막 카메라 422. camera_id 화이트리스트 검증.
- `POST /admin/db/delete-older {before, scope, ..., confirm="DELETE"}` → 기간 이전 PG 삭제. 미래시각 422. aware→naive 정규화. lock_timeout 5s.
- `POST /admin/db/reset-all {confirm="RESET", include_weather?, include_backtests?}` → 적재 테이블 TRUNCATE + crosswalk_* delete_series. **auth.* 불가침.** lock_timeout 5s.

**모델 관리 (master 전용)** — `routers/admin_models.py`
- `GET /admin/models` → models/ 스캔(.pt) + 카메라별 현재 모델
- `POST /admin/models/upload?name=foo.pt` (원시 octet-stream 바디, multipart 불필요) → 파일명 sanitize, 500MB 상한, 고유 tmp
- `POST /admin/models/assign {camera_ids[], person_name?, vehicle_name?, imgsz?}` → 일괄 model_params 패치(원자적). **런너 재시작 후 적용.**
- `DELETE /admin/models/{name}` → 미사용 가중치만(사용 중 409)

**사용자 관리 보강** — `routers/users.py`: ManagedUser+requested_role(역할 부여 시 자동 해소), delete_user/update_user 에 **마지막 마스터 409 가드**(self-delete 와 일관).

## 3. DB / 프론트
- 마이그레이션 `a7c3b9e5f1d8`(auth.users += requested_role, nullable, additive) — **이미 적용됨**(alembic head).
- 프론트 신규 페이지: `pages/{Account,DbAdmin,ModelAdmin}.tsx`. 라우트 `/account`(전체)·`/db`·`/models-admin`(master).
- 헤더 우상단 "관리"→**"내 계정"**(전 사용자). 사이드바 사이트 밖 nav 에 master 그룹(사용자/DB/모델 관리).
- 권한 게이팅: App.tsx 라우트 `isMaster ? : <Navigate/>`. 백엔드가 진짜 가드(require_role("master")).

## 4. 다각도 코드 리뷰 (멀티에이전트, 5차원)
api-contract / rbac-auth / destructive-safety / frontend-correctness / integrity-ingestion.
**31건 제기 → 적대적 검증 19건 확정(critical/high 0).** 전부 수정(`581d18e`). 핵심:
- remove_camera 전역 config 락을 read-modify-write 만으로 축소(긴 DB/HTTP I/O 락 밖) + 데이터→config 순서.
- reset-all/delete-older `SET LOCAL lock_timeout=5s`(적재 INSERT 와 무한대기 방지).
- delete-older 미래시각 422 + aware→naive 정규화.
- delete_user/update_user 마지막 마스터 409.
- 모델 업로드 고유 tmp. 프론트 logout 캐시 clear / isError 상태 / onError 토스트 / scope 리셋.
- **API 계약 꼬임 거의 없음** — 확정 1건은 응답 prometheus 필드 노출 누락(계약 위반 아님, 보강함).

## 5. 보안 리뷰 (공격자 관점, 수정 반영본)
※ `/security-review` 스킬은 로컬전용 브랜치(origin/HEAD 미설정·미push)라 미실행 → 에이전트로 대체.
**확정 취약점: LOW 1건(수정 완료)**
- Prometheus 셀렉터 인젝션: remove_camera 의 `f'{{camera_id="{cid}"}}'` 에 검증 없는 camera_id 삽입 →
  master 가 조작된 cid 로 의도보다 넓은 시리즈 삭제 가능(권한상승·외부악용 아님, master 한정 오삭제 범위 확대).
  → **수정: `_CAMERA_ID_RE` 화이트리스트 검증 추가.**

**양호 판정**: 인가 가드(라우터 require_role master 전수), request-role 가 실권한 미승격, 경로조작 차단
(basename+_SAFE_NAME), SQL 전부 ORM 파라미터화(text()는 상수만), auth.* 불가침, 마지막마스터 가드 일관,
세션(HttpOnly·HS256 명시·exp), CORS/쿠키 조임. **총평: 배포 가능.**

**운영 주의(취약점 아님)**: 프로덕션(HTTPS) 배포 시 `.env COOKIE_SECURE=1`. 모델 업로드는 신뢰된 .pt만
(torch.load=pickle 실행위험, master 전용 수용). `.env MASTER_EMAILS` 사용자는 재로그인 시 역할 재고정.

## 6. 활성화 절차
1. 마이그레이션: **이미 적용**(requested_role). 추가 작업 없음.
2. **API 재시작**(최소 공백): 관리자 PowerShell 새 창에서
   `Stop-Process -Id (Get-NetTCPConnection -LocalPort 8000 -State Listen).OwningProcess -Force`
   → supervisor 가 ~15s 내 새 코드로 재기동(적재 무중단). 미부활 시 run_all 창 Ctrl+C 후 재실행.
3. 프론트 `npm run dev` 새로고침.
4. 모델 교체는 적용 후 **비전 런너 재시작** 필요(UI 배너 안내).

적재 무영향: status 읽기전용, 삭제는 master 명시 실행+타이핑확인+lock_timeout, auth additive.

## 7. /code-review 후속 + cleanup
**recall 중심 코드리뷰(7앵글, critical/high 0). 확정 low/nit 중 실수정 3건(`8309bcf`)**:
- remove_camera config-first(락 안 가드+제거 원자적) → 동시 remove race 제거 + load_config 3→1회.
- delete-older scope=camera camera_id 형식검증 / scope=site 빈 부지 422(오해성 0행 방지).
- 마지막 마스터 가드 상태코드 409 통일(delete_account ↔ users).

**cleanup(`<이 커밋>`, 위험 없는 것만 — 적재 인접 factory.py/archiver.py 는 불간섭 원칙상 보류)**:
- 프론트 역할 상수 공용화 → `frontend/src/lib/roles.ts`(ROLES/ROLE_LABEL/ROLE_LEVEL/ROLE_BADGE_VARIANT),
  Account/UserManagement/Header 중복 제거. DbAdmin 상대시각은 `components/models/format.timeAgo` 재사용(로컬 ago 제거).
- 백엔드 `master_count(db)` → `backend/api/auth.py` 공용화(users·auth 라우터 중복 제거).
- **보류(의도/저영향)**: admin_models `_models_dir`(factory 중복 — ultralytics 무거운 import 회피 위해 의도적
  복제, factory.py 수정은 적재 위험), admin_db Prometheus 헬퍼(archiver 중복 — 동일 이유), Account.fmt(전체일시
  단일 사용), requested_role 해소 시맨틱(master 결정으로 의도).
