# Fluxite — Micro-Site Crowd & Traffic Analytics Platform

**English** · [한국어](README.ko.md)

<p align="center">
  <img src="report/Fluxite_Demonstration.gif" alt="Fluxite dashboard demo" width="880">
</p>

N edge nodes stream video over **HTTP MJPEG**; a main GPU server runs **YOLO** to detect, track,
and aggregate pedestrians and vehicles, then persists to **Prometheus** (real-time TSDB) and
**PostgreSQL** (analytics / ML RDB). On top, a **Site › Camera** hierarchical SPA dashboard provides
visualization, **Prophet** forecasting, and anomaly detection, gated by **Google sign-in + RBAC**
for per-site access control.

A single *site* (intersection / plaza / construction yard) is covered by **multiple cameras** —
the unit of the service is the site, not the individual camera. That is why `cameras.json` is an
array schema from day one, and why round-robin scheduling and the OD (origin→destination) matrix
are first-class. Fluxite is designed as one component of a larger suite of construction tooling.

> Formerly *Smart Intersection Monitoring Platform*; rebranded to **Fluxite**.
> Status: feature-complete, running as a live unattended ingestion stack against two demo cameras.

---

## At a glance

```
[Edge × N] ──MJPEG──▶ [Main (YOLO · threaded capture + batched inference)] ──:9100──▶ [Prometheus :9090] ─┐
 edge/streamer.py       vision/runner.py · Camera × N                        (TSDB 15s raw, 90d ret.)     │ PromQL
                        ├ SimpleTracker (IoU)                                                             ▼
                        ├ pedestrian counter   triple | tripwire | directional             [FastAPI v2 + auth]
                        └ vehicle OD (VehicleFlowCounter)                                   /api/v2/ · Google + RBAC
                                │ per-minute archiver (Prom → PG enriched row)                            ▲
                                ▼                                                                         │ REST
                        [PostgreSQL (Alembic)] ◀──────── JOIN / SELECT ─────────────────────────────────┘
                        ├ traffic_snapshots · vehicle_flows · anomaly_logs · ml_predictions
                        ├ weather_snapshots (Open-Meteo) · model_backtests
                        └ auth schema: users · user_sites
                                ▲ analytics/scheduler.py:
                                  archiver (1 min) · weather (10 min) · anomaly (hourly) · forecast (every 2h) · backtest (weekly)
                                                                                                         │
                        [SPA dashboard :5173]  Site › Camera · React + Vite + TS + custom design ───────┘
```

---

## Features

- **Micro-site model** — multiple cameras aggregated per site; site-level dashboard + per-camera drill-down.
- **Pedestrian counting, 3 modes** — `triple` (3 sequential lines), `tripwire` (single line),
  `directional` (in/out via two lines, vertical Δy). Configured per camera in `cameras.json`
  (Tokyo = directional, Hiroshima = triple).
- **Vehicle OD matrix** — origin→destination counts from multi-line crossings (`VehicleFlowCounter`).
- **Congestion classification** — threshold-based level per camera, surfaced as dashboard badges.
- **Anomaly detection** — rolling-window **z-score** plus **seasonal** detector; written to `anomaly_logs`.
- **Forecasting** — **Prophet** (trend + daily/weekly seasonality + **weather regressor**), rolling 6 h
  horizon refreshed **every 2 hours** and cached in `ml_predictions`.
- **Model bake-off** — backtests Prophet against SARIMA / seasonal-naive / moving-average (MAPE / RMSE),
  on-demand and weekly, into `model_backtests`.
- **Weather ingestion** — Open-Meteo per-site snapshots (rain/snow split) used as ML features.
- **In-browser camera setup** — draw counting lines directly on the live frame with a Fabric.js canvas;
  tune YOLO conf/iou/min-box/aspect per camera, written atomically to `cameras.json`.
- **Auth & RBAC** — Google sign-in → app JWT (HS256, HttpOnly) → roles **master > admin > viewer**,
  per-site scoping, optional email alerts (SMTP). PII isolated in a separate `auth` DB schema.
- **Admin surfaces (master)** — user management, my account, DB management, model management.

---

## Tech stack

| Layer | Technologies |
|---|---|
| **Vision** | Ultralytics YOLO (`yolo26n` + fine-tuned), OpenCV, threaded capture + batched inference |
| **Metrics** | `prometheus-client` exporter (`:9100`), Prometheus (Docker, 127.0.0.1-bound, 90 d retention) |
| **Analytics / ML** | Prophet (+ cmdstan), statsmodels (SARIMA), pandas, scipy; ABC + registry adapters |
| **Backend** | FastAPI, SQLAlchemy 2, PostgreSQL, Alembic, Pydantic v2; PyJWT + google-auth |
| **Frontend** | React 18 + Vite 5 + TypeScript, Tailwind + a custom dark design system, Recharts, Fabric.js, Leaflet, TanStack Query v5 |
| **Ops** | `run_all.ps1` supervisor (auto-restart), conda `vision_project` env, Windows 11 / RTX 4060 |

---

## Data flow — two tracks

| | **Real-time (TSDB)** | **Analytics (RDB)** |
|---|---|---|
| Path | video → YOLO → exporter → Prometheus | Prometheus → archiver → PostgreSQL |
| Resolution | 15 s raw | 1 min down-sampled |
| Retention | 90 d | unlimited |
| Shape | time-series metrics only | series + **events** + **OD** + **forecast cache** |
| ML features | none (labels only) | `day_of_week`, `hour_of_day`, `is_rush_hour`, … |
| Dashboard latency | ~6 s | ~1 min |

**Why both?** The RDB does not just hold a down-sample — it carries ML training features and
non-time-series data (OD pairs, events, forecasts). A meaningful split of responsibilities.

---

## ML pipeline

| Stage | Model / algorithm | Location | Output |
|---|---|---|---|
| 1 | **Ultralytics YOLO** (`yolo26n` + fine-tuned) | `backend/vision/models/` | bbox + class + conf |
| 2 | **SimpleTracker** (greedy IoU) | `backend/vision/engine/tracker.py` | track IDs |
| 3a | **Pedestrian counter** — triple / tripwire / directional | `backend/vision/engine/counter.py` | IN/OUT delta |
| 3b | **VehicleFlowCounter** (OD) | `backend/vision/engine/counter.py` | from→to counts |
| 4 | **Prometheus exporter** | `backend/metrics/exporter.py` | `:9100/metrics` |
| 5 | **archiver** (PromQL → enriched row) | `backend/analytics/etl/archiver.py` | PG INSERT |
| 6 | **z-score / seasonal** anomaly | `backend/analytics/anomaly/` | `anomaly_logs` |
| 7 | **Prophet** (+ weather regressor) | `backend/analytics/forecast/` | `ml_predictions` |

All ML components follow an ABC + registry pattern, so adapters are swappable.

---

## Database schema (Alembic)

```sql
traffic_snapshots   -- 1 row / minute / camera
  timestamp, camera_id, people/vehicles avg/max, in/out/pass_delta, congestion_avg,
  day_of_week, hour_of_day, is_rush_hour, is_weekend (ML features), fps_avg

vehicle_flows       -- 1 row / OD pair / minute   UNIQUE(camera_id, ts, from, to)
anomaly_logs        -- per event: anomaly_type, metric, score, baseline mean/stddev, description
ml_predictions      -- forecast cache: run_at, model_name, metric, horizon_hours, forecast_json, mape, rmse
weather_snapshots   -- per site: temperature, precipitation, rain, snowfall, weather_code, ... UNIQUE(site_id, ts)
model_backtests     -- bake-off: run_at, site/camera, metric, model_name, mape, rmse

auth.users          -- google_sub, email, role(master/admin/viewer), email_alerts, requested_role
auth.user_sites     -- (user_id, site_id) per-site scope   UNIQUE(user_id, site_id)
```

---

## Quick start

```powershell
# 1. Environment (once)
conda create -n vision_project python=3.12 -y
conda activate vision_project
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu124
pip install -r requirements.txt
conda install -c conda-forge prophet -y  # Prophet + cmdstan toolchain (pip build is flaky on Windows)
winget install DenoLand.Deno             # JS runtime for yt-dlp YouTube extraction (skip if RTSP/USB only)

# 2. Secrets — copy the examples and fill in your own (never commit .env)
copy .env.example .env
#   DB_PASS (required). For auth: GOOGLE_CLIENT_ID / JWT_SECRET / MASTER_EMAILS / ADMIN_EMAILS,
#   optional SMTP_USER / SMTP_PASS for email alerts.
copy frontend\.env.example frontend\.env   # VITE_GOOGLE_CLIENT_ID = same client id

# 3. DB schema
python -m alembic upgrade head

# 4. Run — supervisor (edge · runner · scheduler · API + auto-restart). Ctrl+C to stop.
.\scripts\run_all.ps1                       # everything;  -NoApi for ingestion only

# 5. Dashboard (separate terminal)
cd frontend; npm install; npm run dev       # http://localhost:5173 (Google sign-in)
```

For distributed deployment, leave `stream_origin` empty in `cameras.json` so the main node does not
spawn a local edge and instead consumes a remote (e.g. Raspberry Pi) stream. See
[docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) for operations and troubleshooting.

---

## Sample data

[`db_sample_data/`](db_sample_data/) ships a **PII-free snapshot of ~9.7 days of real analytics
data** (2 cameras, 2026-06-10–19: ~27K snapshots, ~20K vehicle-OD rows, weather, forecasts).
Restore it to a fresh DB to explore the dashboard, EDA, and forecasting without running the
pipeline for a week — auth/user data is excluded (schema only):

```powershell
cd db_sample_data; .\restore.ps1     # → DB 'fluxite_sample'; set DB_NAME to it and restart
```

See [db_sample_data/README.md](db_sample_data/README.md) for details.

---

## Project structure

```
project-root/
├── backend/
│   ├── core/        # config (Pydantic) / db / models (_legacy + auth) / ml_config / Alembic migrations
│   ├── edge/        # MJPEG streamer (Raspberry-Pi compatible)
│   ├── vision/      # runner + Camera + threaded grabber + ModelAdapter + counter (3 modes)
│   ├── metrics/     # Prometheus exporter
│   ├── analytics/   # ETL archiver + anomaly (zscore/seasonal) + forecast (prophet/sarima/baseline) + weather + scheduler
│   └── api/         # FastAPI v2 — routers: health/sites/cameras/analytics/ml/auth/users/admin + scope.py (RBAC)
├── frontend/        # SPA (React + Vite + TS + Tailwind + custom design system + Recharts + Fabric.js + Leaflet)
├── config/          # cameras.json (cameras & sites, Pydantic-validated) · ml.json (hyperparameters)
├── docker/          # compose + prometheus.yml
├── docs/            # ARCHITECTURE / DEVELOPMENT / SPRINT_LOG
├── report/          # consolidated reports + phase notes
├── models/          # YOLO weights
├── scripts/         # run_all.ps1 and operational entry points + admin/
└── tests/           # pytest (counting regressions, …)
```

---

## Documentation

| Doc | Contents |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | System, components, ML pipeline, DB schema, design decisions |
| [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) | Environment setup, operations, troubleshooting |
| [docs/SPRINT_LOG.md](docs/SPRINT_LOG.md) | Change history (Sprint 0–8 + v4 Phase 1–3.5) |
| [report/system_overview.md](report/system_overview.md) | One-page consolidated report |
| [report/vision_and_roadmap.md](report/vision_and_roadmap.md) | Service vision · roadmap |

---

## Environment

- **OS** Windows 11 · **Python** 3.12 (`vision_project` conda env) · **PyTorch** 2.6 + CUDA 12.4 · **GPU** RTX 4060 Laptop
- **Prometheus** Docker (127.0.0.1-bound, admin API not externally exposed) · **PostgreSQL** native
- **cmdstan** conda-forge (for Prophet; `run_all.ps1` sets `CMDSTAN` + PATH) · **Pillow** pinned `<12` (avoids an `_imaging` DLL clash)
- **deno** for yt-dlp YouTube extraction (not needed for RTSP/USB) · **Node.js** 20 LTS (frontend)
- **Demo cameras** `intersection_01` (Tokyo Shinjuku, directional) · `intersection_02` (Hiroshima Hondori, triple)

---

## Notes

- **Demo sources** are third-party public YouTube live streams used only for demonstration; this project
  is not affiliated with them. Swap in your own RTSP/USB/MJPEG sources via `cameras.json`.
- **No secrets in the repo** — credentials, the Google client ID, DB password and JWT secret all live in
  `.env` files, which are git-ignored. Copy from the `.env.example` templates.
- **License** — released under the [MIT License](LICENSE).
