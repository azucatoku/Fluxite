"""
이상감지 감지기 레지스트리 + 적재 — forecast registry 와 대칭(Phase 3).

새 감지기 추가 = 여기 1줄 등록. check_all 이 등록된 감지기 전체를 카메라마다 돌려 탐지 →
AnomalyLog 적재. **이메일 경고 훅 자리** = persist_results (다음 세션에 detector-agnostic 하게 추가).
"""
from __future__ import annotations

import datetime as dt

from backend.core.config import load_config
from backend.core.db import SessionLocal
from backend.core.models import AnomalyLog, User, UserSite
from backend.analytics.anomaly.base import AnomalyDetector, AnomalyResult
from backend.analytics.anomaly.zscore import ZScoreDetector
from backend.analytics.anomaly.seasonal import SeasonalAnomalyDetector

# 이름 → 감지기 인스턴스. seasonal 이 기본(시간대×요일유형 베이스라인, 표본 부족 시 1h 롤링 폴백).
ANOMALY_DETECTORS: dict[str, AnomalyDetector] = {
    "seasonal": SeasonalAnomalyDetector(),
}

# UI/발표용 라벨 + 설명.
ANOMALY_META: dict[str, dict[str, str]] = {
    "seasonal": {"label": "계절 이상감지 (시간대×요일)",
                 "description": "같은 시간대·요일유형의 과거 분포 대비 z-score. 데이터가 얇으면 1h 롤링으로 폴백. 강수 여부 부기."},
    "zscore": {"label": "Z-score 이상감지 (1h 롤링)",
               "description": "|z| = |(현재 − 1h평균) / 1h표준편차|. seasonal 의 콜드스타트 폴백."},
}


def persist_results(results: list[AnomalyResult]) -> int:
    """AnomalyResult 목록 → AnomalyLog 적재. 반환 = 적재 행수.
    ★ 이메일 경고 훅 자리(다음 세션): 적재 직후 구독 admin 에게 알림."""
    if not results:
        return 0
    now = dt.datetime.now()
    db = SessionLocal()
    try:
        for r in results:
            db.add(AnomalyLog(
                timestamp=now,
                camera_id=r.camera_id,
                anomaly_type=r.anomaly_type,
                metric=r.metric,
                score=r.score,
                current_value=r.current_value,
                baseline_mean=r.baseline_mean,
                baseline_stddev=r.baseline_stddev,
                description=r.description,
            ))
        db.commit()
        print(f"[anomaly] {len(results)}건 PG 적재")
        try:
            _send_alerts(results, db)
        except Exception as e:  # 이메일 실패가 적재를 막지 않게 격리
            print(f"[anomaly] 이메일 경고 실패: {e}")
        return len(results)
    except Exception as e:
        db.rollback()
        print(f"[anomaly] PG 적재 실패: {e}")
        return 0
    finally:
        db.close()


def _send_alerts(results: list[AnomalyResult], db) -> None:
    """이상 결과를 **알림 ON 사용자 중 해당 사이트 접근 가능한 사람**에게 다이제스트 이메일.
    수신자별 1통(접근 가능 사이트의 이상만). master/admin=전 사이트, viewer=배정 site."""
    from backend.analytics.email import send_email, smtp_configured
    if not smtp_configured():
        return  # 미설정 — 조용히 스킵

    cfg = load_config()
    cam_site = {c.id: c.site_id for c in cfg.cameras}
    all_sites = {s.site_id for s in cfg.sites} | set(cam_site.values())
    site_name = {s.site_id: (s.site_name or s.site_id) for s in cfg.sites}

    recipients = db.query(User).filter(User.email_alerts == True).all()  # noqa: E712
    sent = 0
    for u in recipients:
        if u.role in ("master", "admin"):
            allowed = all_sites
        else:
            allowed = {r[0] for r in db.query(UserSite.site_id).filter(UserSite.user_id == u.id).all()}
        mine = [r for r in results if cam_site.get(r.camera_id) in allowed]
        if not mine:
            continue
        lines = [
            f"- [{site_name.get(cam_site.get(r.camera_id, ''), cam_site.get(r.camera_id, '?'))}] "
            f"{r.camera_id}: {r.description}"
            for r in mine
        ]
        body = (f"Fluxite 이상감지 알림 — {len(mine)}건\n\n" + "\n".join(lines) +
                "\n\n이 메일은 사용자 관리에서 이메일 알림이 켜진 계정에 발송됩니다.")
        if send_email(u.email, f"[Fluxite] 이상감지 {len(mine)}건", body):
            sent += 1
    if sent:
        print(f"[anomaly] 이메일 경고 {sent}명 발송")


def check_all(persist: bool = True) -> dict[str, list[AnomalyResult]]:
    """등록된 감지기 전체를 카메라마다 실행 → (옵션) 적재. scheduler·CLI 가 사용."""
    cfg = load_config()
    results: dict[str, list[AnomalyResult]] = {}
    flat: list[AnomalyResult] = []
    for cam in cfg.cameras:
        cam_results: list[AnomalyResult] = []
        for det in ANOMALY_DETECTORS.values():
            cam_results.extend(det.check_camera(cam.id))
        results[cam.id] = cam_results
        flat.extend(cam_results)
    if persist and flat:
        persist_results(flat)
    if not flat:
        print("[anomaly] 이상 없음")
    return results
