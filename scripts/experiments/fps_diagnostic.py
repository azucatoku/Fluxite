"""
fps 붕괴 원인 계측 — '왜 두 카메라면 fps가 급락하나? GPU는 한가한데?' 를 숫자로 분해.

영상 인코딩 OFF(실험 전용 비용 제거), 차량 추론 유지(실제 부하). 측정:
  · 모드 비교  M0 단일(person+vehicle) / MA 이중-순차 / MB 이중-배치(런너 방식)
  · 컴포넌트별 평균 ms  (read / person infer / vehicle infer / track+count)
  · GPU util 연속 샘플(nvidia-smi)  ← 정말 한가한지
  · 두 카메라 person/vehicle batch_key 호환 여부(=런너가 실제로 배치 가능한지)

standalone. 실행: python scripts/experiments/fps_diagnostic.py
"""
from __future__ import annotations

import os
import sys
import subprocess
import threading
import time
from statistics import mean

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from backend.core.config import load_config
from backend.vision.models.factory import build_person_adapter, build_vehicle_adapter
from backend.vision.engine.tracker import SimpleTracker
from backend.vision.engine.counter import LineCrossingCounter
from backend.vision.engine.grabber import StreamGrabber

CAMERAS = ["intersection_01", "intersection_02"]
LABELS = {"intersection_01": "tokyo", "intersection_02": "hiroshima"}
DURATION = 25          # 모드당 측정 초
YT_FMT = "best[ext=mp4]/best"


def resolve_yt(url, fmt):
    import yt_dlp
    with yt_dlp.YoutubeDL({"format": fmt, "quiet": True, "remote_components": ["ejs:github"]}) as ydl:
        info = ydl.extract_info(url, download=False)
        return info.get("url") or info["formats"][-1]["url"]


class GpuSampler(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.samples = []
        self._stop_evt = threading.Event()

    def run(self):
        while not self._stop_evt.is_set():
            try:
                out = subprocess.run(
                    ["nvidia-smi", "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"],
                    capture_output=True, text=True, timeout=2)
                v = int(out.stdout.strip().splitlines()[0])
                self.samples.append(v)
            except Exception:
                pass
            self._stop_evt.wait(0.3)

    def stop(self):
        self._stop_evt.set()

    def stats(self):
        if not self.samples:
            return "n/a"
        return f"avg {mean(self.samples):.0f}% / max {max(self.samples)}% (n={len(self.samples)})"


def main():
    import torch
    device = "cuda:0" if torch.cuda.is_available() else "cpu"
    cfg = load_config()
    cams = {c: cfg.get(c) for c in CAMERAS}
    print(f"device={device}")

    # batch_key 호환성 (런너가 두 카메라를 한 번에 배치할 수 있나?)
    mc: dict = {}
    padapt = {c: build_person_adapter(cams[c], device, mc) for c in CAMERAS}
    vadapt = {c: build_vehicle_adapter(cams[c], device, mc) for c in CAMERAS}
    print("\n=== batch_key 호환성(런너 배치 가능 여부) ===")
    for cat, ad in (("person", padapt), ("vehicle", vadapt)):
        keys = {c: (ad[c].batch_key() if ad[c] else None) for c in CAMERAS}
        same = keys[CAMERAS[0]] == keys[CAMERAS[1]]
        print(f"  {cat}: tokyo conf={cams['intersection_01'].__getattribute__(cat).conf} "
              f"imgsz={getattr(cams['intersection_01'].model, cat+'_imgsz')} | "
              f"hiroshima conf={cams['intersection_02'].__getattribute__(cat).conf} "
              f"imgsz={getattr(cams['intersection_02'].model, cat+'_imgsz')} → "
              f"{'배치 가능(동일 key)' if same else '배치 불가(key 다름 → 런너도 순차!)'}")

    # 스트림 (둘 다 1080 best) — StreamGrabber(런너와 동일, 최신 프레임)
    grab = {}
    for c in CAMERAS:
        url = resolve_yt(cams[c].stream_origin, YT_FMT)
        grab[c] = StreamGrabber(url, name=LABELS[c])
        grab[c].start()
    print("\n그래버 워밍업…", flush=True)
    t0 = time.time()
    while time.time() - t0 < 40 and any(grab[c].read_latest()[0] is None for c in CAMERAS):
        time.sleep(0.3)

    # 추적/카운팅(부하 동일하게, 결과는 안 봄)
    ptrk = {c: SimpleTracker() for c in CAMERAS}
    vtrk = {c: SimpleTracker() for c in CAMERAS}

    def get_frames(cam_list):
        return {c: grab[c].read_latest()[0] for c in cam_list}

    # GPU 워밍업(첫 추론 cudnn autotune 제외)
    f0 = get_frames(CAMERAS)
    for _ in range(3):
        for c in CAMERAS:
            if f0[c] is not None:
                padapt[c].infer(f0[c]); vadapt[c].infer(f0[c])

    def measure(mode, cam_list, batched):
        gpu = GpuSampler(); gpu.start()
        tread = tpers = tveh = ttrk = 0.0
        loops = 0
        last_seq = {c: -1 for c in cam_list}
        t0 = time.time()
        while time.time() - t0 < DURATION:
            a = time.perf_counter()
            frames = {}
            new = False
            for c in cam_list:
                fr, _, seq = grab[c].read_latest()
                if fr is not None and seq != last_seq[c]:
                    last_seq[c] = seq; new = True
                frames[c] = fr
            tread += time.perf_counter() - a
            if not new or any(frames[c] is None for c in cam_list):
                time.sleep(0.002); continue

            if batched:
                b = time.perf_counter()
                pres = padapt[cam_list[0]].predict_batch([frames[c] for c in cam_list])
                pdets = {c: padapt[cam_list[0]].filter(pres[i]) for i, c in enumerate(cam_list)}
                tpers += time.perf_counter() - b
                b = time.perf_counter()
                vres = vadapt[cam_list[0]].predict_batch([frames[c] for c in cam_list])
                vdets = {c: vadapt[cam_list[0]].filter(vres[i]) for i, c in enumerate(cam_list)}
                tveh += time.perf_counter() - b
            else:
                pdets, vdets = {}, {}
                b = time.perf_counter()
                for c in cam_list:
                    pdets[c] = padapt[c].infer(frames[c])
                tpers += time.perf_counter() - b
                b = time.perf_counter()
                for c in cam_list:
                    vdets[c] = vadapt[c].infer(frames[c])
                tveh += time.perf_counter() - b

            b = time.perf_counter()
            for c in cam_list:
                pt, _ = ptrk[c].update([d.as_track_input() for d in pdets[c]])
                vtrk[c].update([d.as_track_input() for d in vdets[c]])
            ttrk += time.perf_counter() - b
            loops += 1

        el = time.time() - t0
        gpu.stop(); gpu.join(timeout=1)
        fps = loops / el if el else 0
        n = max(loops, 1)
        print(f"\n[{mode}]  카메라/루프당 fps = {fps:.1f}  (loops={loops}, {el:.0f}s, cams={len(cam_list)})")
        print(f"   루프당 평균: read {tread/n*1000:.0f}ms | person {tpers/n*1000:.0f}ms | "
              f"vehicle {tveh/n*1000:.0f}ms | track {ttrk/n*1000:.0f}ms | "
              f"합 {(tread+tpers+tveh+ttrk)/n*1000:.0f}ms")
        print(f"   GPU util: {gpu.stats()}")
        return fps

    print(f"\n측정 시작 (모드당 {DURATION}s, 영상인코딩 OFF, 차량 ON)…")
    measure("M0 단일(tokyo)  person+vehicle", ["intersection_01"], batched=False)
    measure("MA 이중 순차    person+vehicle", CAMERAS, batched=False)
    measure("MB 이중 배치    person+vehicle", CAMERAS, batched=True)

    for c in CAMERAS:
        grab[c].stop()
    print("\n완료.")


if __name__ == "__main__":
    main()
