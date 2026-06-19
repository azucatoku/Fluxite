# Fluxite — 프론트엔드 디자인 추출 브리프 (Claude Design 입력용)

> 목적: 현재 **기능·정보구조·UX가 확정된** 프론트엔드를 Claude Design 에 입력해 **비주얼 디자인 시스템**
> (색·타이포·간격·컴포넌트 스타일, 선택적 다크모드)을 정리·고도화한 뒤, **Claude Code 핸드오프 번들**로
> 코드베이스에 재구현하기 위한 추출 자료. **로직/정보구조/컴포넌트 props 는 유지** — Claude Design 은
> "보이는 것"만 다듬는다(리라이트 아님).

## 0. 제품 한 줄
**Fluxite** — 군중 유동 분석(건설 특화). "부지(Site) 안에 카메라가 있다" 위계를 즉시 인식시키는 데이터
대시보드. 한국어 UI. 데이터 밀도 높음(실시간 메트릭·시계열·OD·예측·이상·날씨).

## 1. 현재 기술 스택 / 디자인 시스템 (그대로 유지할 토대)
- React 18 + Vite + TypeScript / **Tailwind v3** + **shadcn/ui (new-york, slate)** / **Recharts**(차트) /
  **Leaflet**(지도) / **lucide-react**(아이콘) / TanStack Query.
- 테마 = `frontend/src/index.css` 의 **CSS 변수(HSL)** + `tailwind.config.js`. shadcn 토큰 구조:
  `--background/foreground/card/popover/primary/secondary/muted/accent/destructive/border/input/ring`,
  `--radius`. 다크모드 변수는 있으나 토글 없음(현재 **라이트 전용**).
- **현재 팔레트 = 기본 slate(브랜드색 없음)**: primary ≈ 거의 검정(222 47% 11%), accent/secondary = 옅은
  회청, radius 0.5rem. → **개선 여지: 브랜드 액센트·타이포·다크모드·데이터 시각화 색 체계.**
- 폰트: 시스템 스택 + `Pretendard`, `Noto Sans KR`(한글 가독성). 차트 색은 컴포넌트에 하드코딩된 HSL
  (예: 보행자 `hsl(220 80% 50%)`, 차량 `hsl(20 80% 50%)`, 추천 막대 `hsl(45 90% 50%)`).

## 2. 정보 구조(IA) / 네비게이션 (확정 — 유지)
```
로그인(Google GIS) →
[0] 부지 선택(/sites)  ──┐ (헤더/사이드바 브랜드 = 홈 링크)
[1] 부지 컨텍스트(/sites/:siteId)         사이드바: 부지 전환기 + 메뉴
     ├ 대시보드(index)  — 종합 + 카메라 카드 격자 → 카메라 상세 다이얼로그
     ├ 카메라(/cameras) — 좌 목록 / 우 탭(정보·선그리기·detector·OD)
     ├ 분석(/analytics) — 시간대/요일/OD/예측/이상
     └ 모델(/models)    — 모델 비교(백테스트)·데이터가용성·하이퍼파라미터
[관리] 사용자 관리(/users, master 전용)   사이드바/헤더에서 진입·복귀
권한 배지: 마스터/관리자/뷰어. viewer 는 편집 컨트롤 숨김 + 배정 사이트만.
```

## 3. 화면 인벤토리 (각 화면 = Claude Design 에서 폴리시 대상)
| 화면 | 목적 | 핵심 컴포넌트 | 상태(빈/로딩/에러/권한) |
|---|---|---|---|
| **Login** | Google 로그인 | GIS 버튼, 브랜드 로고 카드 | 에러 메시지 |
| **SitePicker** | 부지 카드 격자 | SiteCard(이름·위치·카메라수·집계·날씨뱃지), "새 부지"(admin) | viewer 빈상태(배정 대기) |
| **SiteFormDialog** | 부지 생성/편집 | 폼 + **LocationPicker(지명검색+Leaflet 핀)** | 에러 |
| **SiteDashboard** | 부지 조감 | SiteOverview(집계+날씨), CameraCard 격자 | 0대 빈상태 |
| **CameraDetailDialog** | 카메라 RAW | 큰 MJPEG, **유입/유출 24h 박스(emerald/rose)**, 시계열(Recharts), OD 그리드 | 로딩 |
| **Cameras** | 카메라 관리(마스터-디테일) | CameraList, 탭: 정보/선그리기(Fabric canvas, **선 위 라벨 표시**)/detector(슬라이더+**프리뷰**)/OD | admin 편집/뷰어 읽기 |
| **Analytics** | EDA | DailyPattern(line)·**InOutPattern(시간대 유입/유출 line)**·WeeklyHeatmap·ODHeatmap·**CameraLinePreview(정지/라이브 토글+선·라벨 오버레이)**·Forecast(밴드)·AnomalyLog + 부지/카메라 토글 | 빈/누적중 |
| **Models** | 모델 운영 | ModelComparison(막대+추천)·DataAvailability(게이지)·**운영상태(전폭 3열 strip)**·Forecast/Anomaly 설정카드·**Prophet 곡선(전폭)** | admin 편집 |
| **UserManagement** | 인원 관리(master) | 사용자 카드(아바타·역할 select·사이트 체크박스·이메일알림 토글·배지) | 배정필요/나 배지 |
| **공통 레이아웃** | Header(브랜드·상태배지·권한·로그아웃·관리) + Sidebar(전환기·메뉴) | — | — |

## 4. 공통 UI 패턴 (디자인 일관성 대상)
- 카드(메트릭·격자), 배지(혼잡도·권한·상태), 다이얼로그, 탭, 슬라이더, 게이지/프로그레스, 빈/로딩
  스켈레톤, **토스트(성공 피드백 — 우하단, dep-free `components/ui/toast.tsx`)**, 막대/라인/히트맵 차트,
  지도, 아바타, **캔버스 선·라벨 오버레이(카메라 프리뷰)**.
- 유입/유출 색 관례: **유입=emerald, 유출=rose**(CameraCard·CameraDetail·InOutPattern 일관). 보행자=blue,
  차량=orange, 예측=purple. → 디자인 phase에서 **데이터 시각화 팔레트**로 토큰화 대상.
- 데이터 밀도 높은 대시보드 → **정보 위계·여백·차트 색 체계·반응형 격자**가 디자인 핵심.

## 5. Claude Design 에 요청할 것 (산출물 목표)
1. **브랜드 디자인 시스템**: 1차 브랜드색(액센트) + 보조/위험/성공, **데이터 시각화 팔레트**(보행자/차량/
   예측/이상/날씨 일관 색), 타이포 스케일(한글 포함), 간격·radius·그림자 토큰. → **shadcn CSS 변수로 매핑
   가능한 형태**(HSL).
2. **다크모드** 팔레트(이미 변수 골격 있음 → 값만).
3. **핵심 화면 폴리시**: Login, SitePicker, SiteDashboard, Models(비교 카드), UserManagement 우선.
4. **컴포넌트 스타일 가이드**: 카드/배지/버튼/차트 캔버스 룩.
5. **출력**: Claude Code **핸드오프 번들**(또는 HTML/토큰) — index.css 변수 + 컴포넌트 클래스에 반영 가능.

## 6. 제약 / 가드레일 (반드시 지킬 것)
- **기능·라우팅·컴포넌트 props·데이터 흐름 변경 금지** — 비주얼만.
- 한국어 라벨 유지. 데이터 밀도 유지(요약 카드+상세). 접근성(대비) 고려.
- shadcn 토큰 구조 유지(변수 교체로 전역 반영) — 컴포넌트 대량 재작성 회피.
- 라이브 적재/백엔드와 무관(프론트 전용, 핫리로드).
