"""
★ 탐지 검증용 스크립트 (VERIFY DETECTION) ★

config.json 설정대로 탐지 + 추적 + 선 교차 카운팅을 실행하고
결과를 MP4로 저장합니다. DB 기록은 하지 않습니다.

출력: output/verify_YYYYMMDD_HHMMSS.mp4

사용법:
  python -m backend.vision.tools.verify_detection
  python -m backend.vision.tools.verify_detection --seconds 60
  python -m backend.vision.tools.verify_detection --seconds 30 --no_preview
"""

import os
import sys
import json
import time
import argparse
from datetime import datetime

import cv2
import torch
import yt_dlp
from ultralytics import YOLO

_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, _root)

from backend.vision.engine.tracker import SimpleTracker
from backend.vision.engine.counter import LineCrossingCounter, VehiclePassCounter

CONFIG_PATH = os.path.join(_root, "config.json")
OUTPUT_DIR  = os.path.join(_root, "output")

# 색상 (BGR)
COLOR_PERSON  = (0,   220,   0)    # 초록 — 사람 박스
COLOR_VEHICLE = (255, 140,   0)    # 주황 — 차량 박스
COLOR_P_LINE  = [(0, 0, 255), (0, 200, 255), (0, 255, 100)]   # 보행자 선
COLOR_V_LINE  = [(255, 60, 0), (255, 160, 0), (200, 255, 0)]  # 차량 선
COLOR_TEXT    = (255, 255, 255)
COLOR_BG      = (30, 30, 30)


def _get_stream_url(source: str) -> str:
    if "youtube" in source or "youtu.be" in source:
        print("▶ YouTube 스트림 URL 추출 중...")
        ydl_opts = {"format": "best[ext=mp4]/best", "quiet": True}
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(source, download=False)
            url  = info.get("url") or info["formats"][-1]["url"]
        print("  완료")
        return url
    return source


def _lines_from_cfg(lines_cfg: list):
    return [((ln[0][0], ln[0][1]), (ln[1][0], ln[1][1])) for ln in lines_cfg]


def _draw_lines(frame, lines_cfg: list, colors: list, label_prefix: str):
    """선을 프레임에 그린다."""
    for i, ln in enumerate(lines_cfg):
        c   = colors[i % len(colors)]
        p1  = tuple(ln[0])
        p2  = tuple(ln[1])
        cv2.line(frame, p1, p2, c, 3)
        mid = ((ln[0][0]+ln[1][0])//2, (ln[0][1]+ln[1][1])//2)
        cv2.putText(frame, f"{label_prefix}L{i+1}", mid,
                    cv2.FONT_HERSHEY_SIMPLEX, 0.9, c, 2, cv2.LINE_AA)


def _draw_boxes(frame, tracks, color, label: str):
    """트랙 박스와 ID를 프레임에 그린다."""
    for x1, y1, x2, y2, score, tid in tracks:
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
        cv2.putText(frame, f"{label}#{tid}", (x1, y1-6),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2, cv2.LINE_AA)


def _draw_hud(frame, elapsed: int, frame_no: int, fps_real: float,
              p_cur, p_in, p_out, v_cur, v_total):
    """좌상단 HUD 오버레이"""
    lines = [
        f"[VERIFY]  {elapsed}s  |  frame {frame_no}  |  {fps_real:.1f}fps",
        f"PERSON  cur={p_cur}  IN={p_in}  OUT={p_out}",
        f"VEHICLE cur={v_cur}  PASS={v_total}",
    ]
    x, y0, dy = 16, 36, 36
    for i, txt in enumerate(lines):
        y = y0 + i * dy
        cv2.rectangle(frame, (x-4, y-26), (x + len(txt)*14, y+8), COLOR_BG, -1)
        cv2.putText(frame, txt, (x, y),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.85, COLOR_TEXT, 2, cv2.LINE_AA)


# ── 메인 ─────────────────────────────────────────────────────────────────────
def run(max_seconds: int = 60, preview: bool = True):
    # ── 설정 로드 ─────────────────────────────────────────────────────────────
    if not os.path.exists(CONFIG_PATH):
        print(f"[오류] config.json 없음: {CONFIG_PATH}")
        print("먼저 setup.py를 실행하세요: python -m backend.vision.tools.setup")
        return

    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        cfg = json.load(f)

    source     = cfg["source"]
    model_name = cfg["model"]["name"]
    imgsz      = cfg["model"]["imgsz"]
    p_cfg      = cfg["person"]
    v_cfg      = cfg["vehicle"]
    p_lines_raw = p_cfg.get("lines", [])
    v_lines_raw = v_cfg.get("lines", [])

    if len(p_lines_raw) != 3:
        print("[오류] 보행자 선이 2개 미만입니다. setup.py를 다시 실행하세요.")
        return

    # ── 모델 ─────────────────────────────────────────────────────────────────
    models_dir = os.path.join(_root, "models")
    model_path = os.path.join(models_dir, model_name)
    if not os.path.exists(model_path):
        print(f"▶ {model_name} 없음 → 다운로드 중...")
        prev = os.getcwd(); os.chdir(models_dir)
        YOLO(model_name)
        os.chdir(prev)

    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"▶ 디바이스: {device.upper()}  모델: {model_name}  imgsz={imgsz}")
    model = YOLO(model_path)

    # ── 트래커/카운터 ─────────────────────────────────────────────────────────
    p_tracker = SimpleTracker()
    v_tracker = SimpleTracker()
    p_counter = LineCrossingCounter(_lines_from_cfg(p_lines_raw))
    v_counter = VehiclePassCounter(_lines_from_cfg(v_lines_raw)) if len(v_lines_raw) >= 1 else None

    # ── 스트림 열기 ───────────────────────────────────────────────────────────
    stream_url = _get_stream_url(source)
    cap = cv2.VideoCapture(stream_url)
    if not cap.isOpened():
        print("[오류] 스트림을 열 수 없습니다.")
        return

    fps   = cap.get(cv2.CAP_PROP_FPS) or 30
    w_v   = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h_v   = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    print(f"▶ 스트림: {w_v}x{h_v} @ {fps:.1f}fps  |  최대 {max_seconds}초")

    # ── MP4 출력 ──────────────────────────────────────────────────────────────
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    ts        = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_path  = os.path.join(OUTPUT_DIR, f"verify_{ts}.mp4")
    fourcc    = cv2.VideoWriter_fourcc(*"mp4v")
    out_fps   = fps / 2  # cap.grab()으로 1프레임 건너뛰므로 실제 처리 fps
    writer    = cv2.VideoWriter(out_path, fourcc, out_fps, (w_v, h_v))
    print(f"▶ 저장 경로: {out_path}")
    print("탐지 시작... (종료: q)\n")

    frame_count = 0
    start_time  = time.time()
    ALL_CLASSES = [0, 2, 3, 5, 7]

    while True:
        ret, frame = cap.read()
        if not ret:
            break
        cap.grab()  # 버퍼 밀림 방지: 1프레임 건너뛰기
        elapsed = time.time() - start_time
        if elapsed >= max_seconds:
            print(f"\n{max_seconds}초 완료 — 종료")
            break

        # ── 탐지 ──────────────────────────────────────────────────────────────
        results = model.predict(
            frame,
            imgsz   = imgsz,
            conf    = min(p_cfg["conf"], v_cfg["conf"]),
            classes = ALL_CLASSES,
            iou     = 0.65,
            max_det = 300,
            verbose = False,
            device  = device,
        )

        person_dets, vehicle_dets = [], []
        for r in results:
            for box in r.boxes:
                x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
                w, h   = x2-x1, y2-y1
                score  = round(float(box.conf[0]), 3)
                cls    = int(box.cls[0])
                if cls == 0:
                    if w < p_cfg["min_box"] or h < p_cfg["min_box"]: continue
                    if score < p_cfg["conf"]: continue
                    aspect = w / max(h, 1)
                    if not (p_cfg["aspect_min"] <= aspect <= p_cfg["aspect_max"]): continue
                    person_dets.append([x1, y1, x2, y2, score])
                else:
                    if w < v_cfg["min_box"] or h < v_cfg["min_box"]: continue
                    if score < v_cfg["conf"]: continue
                    aspect = w / max(h, 1)
                    if not (v_cfg["aspect_min"] <= aspect <= v_cfg["aspect_max"]): continue
                    vehicle_dets.append([x1, y1, x2, y2, score])

        # ── 추적 + 카운팅 ─────────────────────────────────────────────────────
        p_tracks, p_purged = p_tracker.update(person_dets)
        v_tracks, v_purged = v_tracker.update(vehicle_dets)

        p_counter.update(p_tracks)
        p_counter.finalize(p_purged)
        if v_counter:
            v_counter.update(v_tracks)
            v_counter.finalize(v_purged)

        # ── 시각화 ────────────────────────────────────────────────────────────
        vis = frame.copy()

        # 선 그리기
        _draw_lines(vis, p_lines_raw, COLOR_P_LINE, "P")
        if v_lines_raw:
            _draw_lines(vis, v_lines_raw, COLOR_V_LINE, "V")

        # 박스 그리기
        _draw_boxes(vis, p_tracks, COLOR_PERSON, "P")
        _draw_boxes(vis, v_tracks, COLOR_VEHICLE, "V")

        # HUD
        fps_real = frame_count / elapsed if elapsed > 0 else 0
        p_in, p_out = p_counter.summary()
        v_total = v_counter.summary() if v_counter else 0
        _draw_hud(vis, int(elapsed), frame_count, fps_real,
                  len(p_tracks), p_in, p_out,
                  len(v_tracks), v_total)

        writer.write(vis)

        if preview:
            cv2.imshow("[VERIFY] 탐지 확인 — q로 종료", vis)
            if cv2.waitKey(1) & 0xFF == ord('q'):
                print("\n사용자 종료")
                break

        frame_count += 1
        if frame_count % 30 == 0:
            print(f"  [{int(elapsed):>3}s | {frame_count:>5}f] "
                  f"사람 {len(p_tracks)}명(IN{p_in}/OUT{p_out}) | "
                  f"차량 {len(v_tracks)}대(통과{v_total}) | "
                  f"{fps_real:.1f}fps")

    cap.release()
    writer.release()
    if preview:
        cv2.destroyAllWindows()

    elapsed_total = int(time.time() - start_time)
    p_in, p_out = p_counter.summary()
    v_total = v_counter.summary() if v_counter else 0

    print(f"\n완료 ({elapsed_total}초 / {frame_count}프레임)")
    print(f"보행자: IN={p_in}  OUT={p_out}")
    print(f"차량:   통과={v_total}")
    print(f"저장됨: {out_path}")


# ── 엔트리포인트 ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    parser = argparse.ArgumentParser("★ 탐지 검증용 ★")
    parser.add_argument("--seconds",    type=int,  default=60,
                        help="녹화 시간 (초, 기본값: 60)")
    parser.add_argument("--no_preview", action="store_true",
                        help="OpenCV 미리보기 창 없이 헤드리스 실행")
    args = parser.parse_args()
    run(max_seconds=args.seconds, preview=not args.no_preview)
