"""
트립와이어 카운팅 + 보행자 카운팅 모드 검증 회귀 테스트.

가드 대상:
  · TripwireCounter 방향 판정(음→양 유입 / 양→음 유출 / 동일쪽·미소멸 미집계)
  · CameraConfig._validate_person_lines 모드별(triple=3선, tripwire=1선, 미지정=triple 하위호환)
  · _template_class_configs: 첫 카메라가 tripwire 여도 신규 템플릿은 triple+3선(회귀 가드)
"""
from __future__ import annotations

import pytest

from backend.vision.engine.counter import TripwireCounter

# 수평선 (0,100)->(200,100): _side = (200)*(py-100)-0 → py>100 양(+1), py<100 음(-1)
_LINE = ((0, 100), (200, 100))


def _track(tid, y):
    """중심 y 가 주어지도록 한 박스 트랙 [x1,y1,x2,y2,score,id]."""
    return [50, y - 10, 60, y + 10, 0.9, tid]


def test_tripwire_in():
    tc = TripwireCounter(_LINE)
    tc.update([_track(1, 50)])    # 위(음)
    tc.update([_track(1, 150)])   # 아래(양) → 음→양 = 유입
    tc.finalize([1])
    assert tc.summary() == (1, 0)
    assert tc.pop_deltas() == (1, 0)


def test_tripwire_out():
    tc = TripwireCounter(_LINE)
    tc.update([_track(2, 150)])   # 양
    tc.update([_track(2, 50)])    # 음 → 양→음 = 유출
    tc.finalize([2])
    assert tc.summary() == (0, 1)


def test_tripwire_same_side_no_count():
    tc = TripwireCounter(_LINE)
    tc.update([_track(3, 40)])
    tc.update([_track(3, 30)])    # 같은 쪽(음) → 미집계
    tc.finalize([3])
    assert tc.summary() == (0, 0)


def test_tripwire_unpurged_no_count():
    tc = TripwireCounter(_LINE)
    tc.update([_track(4, 50)])
    tc.update([_track(4, 150)])   # 넘었지만 finalize(소멸) 전 → 아직 미집계
    assert tc.summary() == (0, 0)
    tc.finalize([99])             # 다른 tid 소멸 → 영향 없음
    assert tc.summary() == (0, 0)


# ── config 모드 검증 ────────────────────────────────────────────────────────
def _camera_dict(mode, nlines):
    labels = ["near", "mid", "far"]
    lines = [{"label": (labels[i] if mode != "tripwire" else "io"), "points": [[0, 0], [10, 10]]}
             for i in range(nlines)]
    person = {"conf": 0.2, "iou": 0.5, "min_box": 10, "aspect_min": 0.1, "aspect_max": 2.5, "lines": lines}
    if mode is not None:
        person["count_mode"] = mode
    return dict(
        id="t", source="x",
        model={"person_name": "p.pt", "person_imgsz": 1920, "vehicle_name": "v.pt", "vehicle_imgsz": 1280},
        person=person,
        vehicle={"conf": 0.4, "iou": 0.5, "min_box": 10, "aspect_min": 0.1, "aspect_max": 2.5,
                 "lines": [{"label": "a", "points": [[0, 0], [1, 1]]}]},
    )


def test_config_triple_3_ok():
    from backend.core.config import CameraConfig
    c = CameraConfig(**_camera_dict("triple", 3))
    assert c.person.count_mode == "triple"


def test_config_tripwire_1_ok():
    from backend.core.config import CameraConfig
    c = CameraConfig(**_camera_dict("tripwire", 1))
    assert c.person.count_mode == "tripwire"


def test_config_default_mode_is_triple():
    from backend.core.config import CameraConfig
    c = CameraConfig(**_camera_dict(None, 3))   # count_mode 미지정 = 레거시 하위호환
    assert c.person.count_mode == "triple"


@pytest.mark.parametrize("mode,n", [("tripwire", 3), ("triple", 1), ("bogus", 3)])
def test_config_invalid_combinations_rejected(mode, n):
    from backend.core.config import CameraConfig
    with pytest.raises(Exception):
        CameraConfig(**_camera_dict(mode, n))


def test_template_is_triple_even_when_first_camera_tripwire():
    """회귀 가드: 첫 카메라가 tripwire 여도 신규 카메라 템플릿은 triple+3선(create_camera 500 방지)."""
    from backend.core.config import AppConfig, CameraConfig
    from backend.api.routers.cameras import _template_class_configs
    first = CameraConfig(**_camera_dict("tripwire", 1))
    app_cfg = AppConfig(metrics_port=9100, sites=[], cameras=[first])
    person_tpl, _ = _template_class_configs(app_cfg)
    assert person_tpl.count_mode == "triple"
    assert len(person_tpl.lines) == 3


# ── DirectionalCounter (방향 분리: in선=유입/far, out선=유출/near, 세로이동 기준) ──────
from backend.vision.engine.counter import DirectionalCounter

_IN_LINE = ((0, 300), (200, 300))    # 위쪽(far)
_OUT_LINE = ((0, 700), (200, 700))   # 아래쪽(near)


def test_directional_in():
    dc = DirectionalCounter(in_line=_IN_LINE, out_line=_OUT_LINE)
    dc.update([_track(1, 250)])   # in선 위
    dc.update([_track(1, 350)])   # 아래로 통과(dy>0) → 유입
    dc.finalize([1])
    assert dc.summary() == (1, 0)


def test_directional_out():
    dc = DirectionalCounter(in_line=_IN_LINE, out_line=_OUT_LINE)
    dc.update([_track(2, 750)])   # out선 아래
    dc.update([_track(2, 650)])   # 위로 통과(dy<0) → 유출
    dc.finalize([2])
    assert dc.summary() == (0, 1)


def test_directional_through_down_counts_in_once():
    """위→아래로 두 선을 다 통과해도 dy>0 한 방향이라 유입 1회만(이중집계 없음)."""
    dc = DirectionalCounter(in_line=_IN_LINE, out_line=_OUT_LINE)
    dc.update([_track(3, 250)])
    dc.update([_track(3, 500)])
    dc.update([_track(3, 750)])
    dc.finalize([3])
    assert dc.summary() == (1, 0)


def test_directional_no_cross():
    dc = DirectionalCounter(in_line=_IN_LINE, out_line=_OUT_LINE)
    dc.update([_track(4, 250)])
    dc.update([_track(4, 260)])   # 두 선 다 안 넘음
    dc.finalize([4])
    assert dc.summary() == (0, 0)


def _directional_camera(labels):
    d = _camera_dict("directional", 0)
    d["person"]["lines"] = [{"label": l, "points": [[0, i * 5], [10, i * 5 + 10]]} for i, l in enumerate(labels)]
    return d


def test_config_directional_ok():
    from backend.core.config import CameraConfig
    c = CameraConfig(**_directional_camera(["in", "out"]))
    assert c.person.count_mode == "directional"


@pytest.mark.parametrize("labels", [["in", "in"], ["near", "mid"], ["in", "out", "in"], ["io"]])
def test_config_directional_invalid_rejected(labels):
    from backend.core.config import CameraConfig
    with pytest.raises(Exception):
        CameraConfig(**_directional_camera(labels))
