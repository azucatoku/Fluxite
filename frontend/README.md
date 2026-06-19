# Frontend — Smart Intersection Monitoring (SPA)

Sprint 5 부터 채워지는 SPA. **부지(site) 단위 통합 시야**가 핵심:
한 부지 = 여러 카메라가 한 교차로/광장/블록을 커버 = "마이크로 부지 분석 서비스" 한 단위.

## 스택

| | |
|---|---|
| 프레임워크 | React 18 + Vite 5 + TypeScript |
| UI | Tailwind CSS + shadcn/ui (`new-york` 스타일, slate) |
| 차트 | Recharts |
| 라우팅 | React Router v6 |
| 데이터 패칭 | TanStack Query v5 |
| 영상 위 선 그리기 | (Sprint 6) Fabric.js |

## 백엔드 연결

Vite dev proxy:
- `/api/*` → FastAPI v2 (`http://localhost:8000`)
- `/prom/*` → Prometheus (`http://localhost:9090`)
- 엣지 MJPEG (`http://localhost:8001/stream`) 은 `<img>` 가 cameras.json 의 source URL 을 직접 호출

## 첫 셋업

```bash
# Node.js 20 LTS 가 필요합니다 (현재 머신에 미설치 — winget install OpenJS.NodeJS.LTS 권장)
cd frontend
npm install
npm run dev          # http://localhost:5173
```

## 디렉토리

```
frontend/
├── src/
│   ├── pages/
│   │   ├── Dashboard.tsx   # B — 부지 통합 카드 + 카메라 카드 격자 + 드릴다운 (Sprint 5)
│   │   ├── Cameras.tsx     # A — 읽기 전용 (Sprint 5) → CRUD + 웹 setup (Sprint 6)
│   │   ├── Analytics.tsx   # C — placeholder (Sprint 7)
│   │   └── Models.tsx      # D — placeholder (Sprint 8)
│   ├── components/
│   │   ├── layout/         # Sidebar, Header, AppLayout
│   │   ├── dashboard/      # SiteOverview, CameraCard, CameraDetailDialog
│   │   └── ui/             # shadcn/ui (card, button, dialog, badge, skeleton)
│   ├── api/
│   │   ├── client.ts       # fetch 래퍼 + Prometheus PromQL helper
│   │   ├── v2.ts           # FastAPI v2 엔드포인트 클라이언트
│   │   └── prometheus.ts   # 실시간 메트릭 수집
│   ├── lib/utils.ts        # cn() (clsx + tailwind-merge)
│   ├── types.ts            # 백엔드 응답 타입
│   ├── App.tsx
│   ├── main.tsx
│   └── index.css
├── components.json         # shadcn 설정
├── tailwind.config.js
├── postcss.config.js
├── vite.config.ts
├── tsconfig.json
├── tsconfig.app.json
├── tsconfig.node.json
├── index.html
└── package.json
```

## Sprint 진행

- ✅ **Sprint 5** — 스캐폴드 + Dashboard (부지 통합 시야)
- ✅ **Sprint 6** — Cameras master-detail (CRUD + Fabric.js 캔버스 선 그리기, setup.py CLI 대체)
- ⏳ **Sprint 7** — Analytics (시간대 패턴, OD heatmap, Prophet 예측 곡선)
- ⏳ **Sprint 8** — Models (이상감지/예측 모델 비교, 하이퍼파라미터)
- ⏳ **Sprint 9** — 상위 셸 (다른 건축 도구들과 묶이는 모노레포 또는 Module Federation)
