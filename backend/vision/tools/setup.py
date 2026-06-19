"""
스마트 교차로 설정 도구 (setup.py)

실행하면:
  1) 영상 소스에서 프레임 1장 캡처
  2) [보행자] 선 3개 마우스로 그리기
  3) [보행자] 탐지 파라미터 입력
  4) [차량]   선 N개 마우스로 그리기 (q로 완료)
  5) [차량]   탐지 파라미터 입력
  6) config.json 저장

사용법:
  python -m backend.vision.tools.setup
  python -m backend.vision.tools.setup --source "영상경로_또는_URL"
"""

import os
import sys
import json
import argparse
import cv2

_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, _root)

CONFIG_PATH  = os.path.join(_root, "config.json")
DEFAULT_URL  = "https://www.youtube.com/watch?v=6dp-bvQ7RWo"
CAPTURE_SKIP = 30  # 스트림 초반 흔들림 방지: N프레임 건너뛰고 캡처

# 기본값 (이전 실험에서 최적화된 값)
DEFAULTS = {
    "source":     DEFAULT_URL,
    "camera_id":  "intersection_01",
    "model": {
        "name":  "yolo26n_fine-tuned.pt",
        "imgsz": 1920,
    },
    "person": {
        "conf":       0.15,
        "iou":        0.65,
        "min_box":    10,
        "aspect_min": 0.15,
        "aspect_max": 2.5,
        "lines": [
            [[764, 660],  [1664, 990]],
            [[951, 509],  [1736, 777]],
            [[1098, 383], [1789, 606]],
        ],
    },
    "vehicle": {
        "conf":       0.30,
        "iou":        0.50,
        "min_box":    40,
        "aspect_min": 0.5,
        "aspect_max": 5.0,
        "lines": [],
    },
    "metrics_port": 9100,
}


# ── 영상에서 프레임 1장 캡처 ─────────────────────────────────────────────────
def _capture_frame(source: str):
    """YouTube URL이면 yt_dlp로 스트림 URL 추출 후 캡처"""
    if "youtube" in source or "youtu.be" in source:
        try:
            import yt_dlp
            print("▶ YouTube 스트림 URL 추출 중...")
            ydl_opts = {"format": "best[ext=mp4]/best", "quiet": True}
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(source, download=False)
                source = info.get("url") or info["formats"][-1]["url"]
            print("  완료")
        except Exception as e:
            print(f"[오류] YouTube URL 추출 실패: {e}")
            return None

    cap = cv2.VideoCapture(source)
    if not cap.isOpened():
        print(f"[오류] 소스를 열 수 없습니다: {source}")
        return None

    for _ in range(CAPTURE_SKIP):
        cap.read()
    ret, frame = cap.read()
    cap.release()

    if not ret:
        print("[오류] 프레임을 읽을 수 없습니다.")
        return None
    return frame


# ── OpenCV 마우스 선 그리기 UI ────────────────────────────────────────────────
def _draw_lines_ui(frame, title: str, exact: int = 0, colors=None) -> list:
    """
    마우스 클릭으로 선을 그리는 UI.
    exact > 0 이면 정확히 그 개수만큼 그려야 종료 가능.
    exact == 0 이면 개수 제한 없음 ('q'로 종료).
    returns: [[[x1,y1],[x2,y2]], ...]
    """
    if colors is None:
        colors = [(0, 0, 255), (0, 255, 0), (255, 128, 0),
                  (0, 255, 255), (255, 0, 255), (128, 255, 0)]

    lines      = []
    current_pt = []

    def mouse_cb(event, x, y, flags, param):
        if event == cv2.EVENT_LBUTTONDOWN:
            current_pt.append((x, y))
            if len(current_pt) == 2:
                lines.append([list(current_pt[0]), list(current_pt[1])])
                print(f"  선 {len(lines)}: {current_pt[0]} → {current_pt[1]}")
                current_pt.clear()

    cv2.namedWindow(title, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(title, 1280, 720)
    cv2.setMouseCallback(title, mouse_cb)

    if exact > 0:
        print(f"\n[{title}] 마우스로 선 {exact}개를 그리세요.")
        print(f"  · 클릭 두 번 = 선 1개 / 정확히 {exact}개 그리면 자동으로 넘어갑니다.")
    else:
        print(f"\n[{title}] 마우스로 선을 원하는 만큼 그리세요.")
        print("  · 클릭 두 번 = 선 1개 / 완료되면 'q' 키를 누르세요.")
        print("  · 선이 없어도 'q'로 넘어갈 수 있습니다.")

    while True:
        img = frame.copy()

        # 완성된 선 그리기
        for i, ln in enumerate(lines):
            c = colors[i % len(colors)]
            cv2.line(img, tuple(ln[0]), tuple(ln[1]), c, 3)
            mid = ((ln[0][0]+ln[1][0])//2, (ln[0][1]+ln[1][1])//2)
            cv2.putText(img, f"L{i+1}", mid, cv2.FONT_HERSHEY_SIMPLEX, 1.2, c, 3)

        # 첫 번째 점만 찍힌 경우 미리보기
        if current_pt:
            cv2.circle(img, current_pt[0], 8, (0, 255, 255), -1)

        # 안내 문구
        status = f"Lines: {len(lines)}"
        if exact > 0:
            status += f" / {exact}"
        cv2.putText(img, status, (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (255, 255, 255), 3)
        if exact == 0:
            cv2.putText(img, "Q: done", (20, 80), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (200, 200, 200), 2)

        cv2.imshow(title, img)
        key = cv2.waitKey(30) & 0xFF

        # 정해진 개수 완성 → 자동 종료
        if exact > 0 and len(lines) == exact:
            break
        # q 키 → 수동 종료 (exact == 0 모드)
        if exact == 0 and key == ord('q'):
            break

    cv2.destroyWindow(title)
    return lines


# ── 파라미터 입력 헬퍼 ────────────────────────────────────────────────────────
def _ask(prompt: str, default, cast=float):
    raw = input(f"  {prompt} [기본값: {default}]: ").strip()
    if raw == "":
        return default
    try:
        return cast(raw)
    except ValueError:
        print(f"  [경고] 잘못된 입력 — 기본값 {default} 사용")
        return default


# ── 메인 ─────────────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser("교차로 탐지 설정 도구")
    parser.add_argument("--source", type=str, default="",
                        help="영상 소스 (URL 또는 파일 경로). 비워두면 현재 config.json 값 사용.")
    parser.add_argument("--skip_frame", action="store_true",
                        help="프레임 캡처를 건너뛰고 기존 config.json 값 유지")
    args = parser.parse_args()

    # 기존 config.json 로드 (없으면 defaults)
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            cfg = json.load(f)
        print(f"▶ 기존 config.json 로드: {CONFIG_PATH}")
    else:
        cfg = DEFAULTS.copy()
        print("▶ config.json 없음 — 기본값으로 시작")

    # 소스 결정 (args > 대화형 입력 > 기존 config)
    if args.source:
        cfg["source"] = args.source
    current_source = cfg.get("source", DEFAULT_URL)
    new_source = input(f"  영상 소스 URL 또는 파일 경로 [기본값: {current_source}]: ").strip()
    if new_source:
        cfg["source"] = new_source
    source = cfg["source"]
    print(f"▶ 영상 소스: {source}")

    # 카메라 ID
    cam_id = input(f"  camera_id [기본값: {cfg.get('camera_id','intersection_01')}]: ").strip()
    if cam_id:
        cfg["camera_id"] = cam_id

    # ── 모델 설정 ────────────────────────────────────────────────────────────
    print("\n──────────────────────────── 모델 설정 ────────────────────────────────")
    m = cfg.setdefault("model", DEFAULTS["model"].copy())
    mn = input(f"  모델 파일명 [기본값: {m.get('name','yolo26s.pt')}]: ").strip()
    if mn:
        m["name"] = mn
    m["imgsz"] = int(_ask("imgsz (입력 해상도)", m.get("imgsz", 1920), int))

    # ── 프레임 캡처 ──────────────────────────────────────────────────────────
    if args.skip_frame:
        frame = None
        print("\n▶ --skip_frame 옵션 — 프레임 캡처 건너뜀")
    else:
        print("\n▶ 영상에서 기준 프레임 캡처 중...")
        frame = _capture_frame(source)
        if frame is None:
            print("[오류] 프레임을 가져올 수 없습니다. --skip_frame 옵션을 사용하거나 소스를 확인하세요.")
            sys.exit(1)
        print(f"  프레임 크기: {frame.shape[1]}x{frame.shape[0]}")

    # ── 보행자 설정 ──────────────────────────────────────────────────────────
    print("\n──────────────────────────── 보행자 설정 ──────────────────────────────")
    p = cfg.setdefault("person", DEFAULTS["person"].copy())

    if frame is not None:
        print("▶ 보행자 선 3개를 그리세요:")
        print("  lines[0] = 교차로 가까운 쪽 (OUT 기준선)")
        print("  lines[2] = 교차로 먼 쪽     (IN 기준선)")
        p_lines = _draw_lines_ui(frame, "보행자 선 설정 (3개 필수)", exact=3,
                                 colors=[(0,0,255),(0,200,255),(0,255,0)])
        p["lines"] = p_lines
    else:
        print(f"  기존 보행자 선 {len(p.get('lines',[]))}개 유지")

    print("\n  보행자 탐지 파라미터:")
    p["conf"]       = _ask("conf (신뢰도 임계값)", p.get("conf", 0.25))
    p["iou"]        = _ask("iou  (NMS 임계값)",   p.get("iou",  0.65))
    p["min_box"]    = int(_ask("min_box (최소 박스 크기 px)", p.get("min_box", 10), int))
    p["aspect_min"] = _ask("aspect_min (가로/세로 비율 최소)", p.get("aspect_min", 0.15))
    p["aspect_max"] = _ask("aspect_max (가로/세로 비율 최대)", p.get("aspect_max", 2.5))

    # ── 차량 설정 ────────────────────────────────────────────────────────────
    print("\n──────────────────────────── 차량 설정 ────────────────────────────────")
    v = cfg.setdefault("vehicle", DEFAULTS["vehicle"].copy())

    if frame is not None:
        print("▶ 차량 선을 원하는 만큼 그리세요 (없어도 됨, 'q'로 완료):")
        print("  lines[0] = 교차로 가까운 쪽 (OUT 기준선)")
        print("  lines[-1]= 교차로 먼 쪽     (IN 기준선)")
        v_lines = _draw_lines_ui(frame, "차량 선 설정 (q로 완료)", exact=0,
                                 colors=[(255,128,0),(255,200,0),(255,0,128)])
        v["lines"] = v_lines
    else:
        print(f"  기존 차량 선 {len(v.get('lines',[]))}개 유지")

    print("\n  차량 탐지 파라미터:")
    v["conf"]       = _ask("conf (신뢰도 임계값)", v.get("conf", 0.30))
    v["iou"]        = _ask("iou  (NMS 임계값)",   v.get("iou",  0.50))
    v["min_box"]    = int(_ask("min_box (최소 박스 크기 px)", v.get("min_box", 40), int))
    v["aspect_min"] = _ask("aspect_min (가로/세로 비율 최소)", v.get("aspect_min", 0.5))
    v["aspect_max"] = _ask("aspect_max (가로/세로 비율 최대)", v.get("aspect_max", 5.0))

    # ── 메트릭 포트 ─────────────────────────────────────────────────────────
    cfg["metrics_port"] = int(_ask("Prometheus 메트릭 포트", cfg.get("metrics_port", 9100), int))

    # ── 저장 ─────────────────────────────────────────────────────────────────
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    print(f"\n✓ config.json 저장 완료: {CONFIG_PATH}")
    print(json.dumps(cfg, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
