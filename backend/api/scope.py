"""
스코프 해석 helper — Sprint 7.

Analytics/ML 라우터가 단일 카메라(`camera_id`) 또는 부지 통합(`site_id`)
중 한 가지 모드로 요청을 받을 수 있게 한다. 비전(다중 카메라가 한 부지를
커버하는 마이크로 부지 분석 서비스) 정렬을 위해 모든 분석 endpoint 에
대칭적으로 적용한다.

규칙:
- camera_id 와 site_id 는 mutually exclusive (둘 다 지정 시 400)
- 둘 다 없으면 400
- site_id 면 cameras.json 에서 그 site 에 속한 모든 camera_id 를 반환
"""

from __future__ import annotations

from typing import Optional

from fastapi import HTTPException

from backend.core.config import load_config


def resolve_camera_ids(camera_id: Optional[str], site_id: Optional[str],
                       user=None, db=None) -> list[str]:
    """camera_id 또는 site_id → [camera_id, ...] 로 해석.
    user/db 가 주어지면 viewer 의 사이트 스코프 접근을 검증(미허용 site → 403; admin/master 통과)."""
    if camera_id and site_id:
        raise HTTPException(
            status_code=400,
            detail="camera_id 와 site_id 는 동시에 지정할 수 없습니다",
        )
    if not camera_id and not site_id:
        raise HTTPException(
            status_code=400,
            detail="camera_id 또는 site_id 중 하나는 필요합니다",
        )

    cfg = load_config()
    if camera_id:
        ids = [camera_id]
        target_sites = {c.site_id for c in cfg.cameras if c.id == camera_id}
        if not target_sites:  # 미존재 camera — enforce-first(빈 집합이 검증 우회하지 않도록)
            raise HTTPException(status_code=404, detail=f"camera_id '{camera_id}' 를 찾을 수 없습니다")
    else:
        ids = [c.id for c in cfg.cameras if c.site_id == site_id]
        if not ids:
            raise HTTPException(
                status_code=404,
                detail=f"site_id '{site_id}' 에 속한 카메라가 없습니다",
            )
        target_sites = {site_id}

    if user is not None and db is not None:
        from backend.api.auth import assert_site_access
        assert_site_access(user, target_sites, db)
    return ids
