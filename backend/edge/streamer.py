"""
엣지 노드 영상 스트리머 — 다른 터미널/라즈베리파이에서 실행해 영상만 송출.

소스 (YouTube / RTSP / 파일 / USB 카메라 인덱스) 를 받아 MJPEG over HTTP 로
노출한다. 메인 노드는 `cv2.VideoCapture("http://host:port/stream")` 로 그대로
잡거나 브라우저에서 `<img src=...>` 로 라이브 영상을 본다.

YOLO 같은 무거운 의존을 가지지 않으므로 라즈베리파이에서도 동일하게 동작.

사용:
  # YouTube 시뮬레이션 (시연용)
  python -m backend.edge.streamer --camera-id intersection_01 \
      --source "https://www.youtube.com/watch?v=6dp-bvQ7RWo" --port 8001

  # USB 웹캠 (라즈베리파이 실제)
  python -m backend.edge.streamer --camera-id intersection_02 --source 0 --port 8002

  # RTSP 카메라
  python -m backend.edge.streamer --camera-id intersection_03 \
      --source "rtsp://user:pass@host/stream" --port 8003

엔드포인트:
  GET /stream         multipart/x-mixed-replace MJPEG (cv2 / 브라우저 모두 호환)
  GET /snapshot.jpg   가장 최근 1장 JPEG (대시보드 카드 썸네일용)
  GET /info           JSON 메타 (camera_id, source, 해상도, fps, uptime)
  GET /health         JSON {status: ok|degraded|down}
"""

from __future__ import annotations

import argparse
import os
import sys
import threading
import time

# Windows cp949 콘솔에서 em-dash 등 유니코드 문자 print 가 실패하면 uvicorn
# lifespan 이 중단되므로 stdout/stderr 를 utf-8 로 재구성.
# 또한 PowerShell 백그라운드 redirect 시 buffered output 으로 로그가 안 보이는
# 문제 회피용 line_buffering=True.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace",  # type: ignore[attr-defined]
                            line_buffering=True)
    except Exception:
        pass
from contextlib import asynccontextmanager
from typing import Optional

import cv2
import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse, JSONResponse


# ── 소스 해석 ──────────────────────────────────────────────────────────────
def _is_youtube(s: str) -> bool:
    return "youtube.com" in s or "youtu.be" in s


def _resolve_source(source: str) -> str | int:
    """source 가 정수 문자열이면 int (USB 카메라), YouTube 면 yt-dlp 추출,
    그 외는 그대로 (RTSP/HTTP/파일)."""
    s = source.strip()
    if s.isdigit():
        return int(s)
    if _is_youtube(s):
        import yt_dlp  # 지연 import — RTSP/USB 만 쓸 환경에는 yt-dlp 없어도 됨
        print(f"  YouTube 스트림 URL 추출: {s}")
        # yt-dlp(2026.03+) 는 YouTube JS 챌린지(n-sig 등) 를 풀려면 JS 런타임(deno)
        # + EJS "challenge solver script" 가 필요하다. remote_components 로 그 솔버를
        # github 에서 받아 캐시(최초 1회). 없으면 "some formats may be missing" 경고와
        # 함께 포맷 누락 위험 — 장기 무인 운영에서 스트림 해석 실패의 잠재 원인.
        with yt_dlp.YoutubeDL({"format": "best[ext=mp4]/best", "quiet": True,
                               "remote_components": ["ejs:github"]}) as ydl:
            info = ydl.extract_info(s, download=False)
            return info.get("url") or info["formats"][-1]["url"]
    return s


# ── 캡처 워커 ──────────────────────────────────────────────────────────────
class FrameGrabber(threading.Thread):
    """
    백그라운드 스레드: 소스에서 계속 프레임을 읽어 latest_jpeg 에 보관.
    모든 HTTP 클라이언트가 동일한 latest 를 공유 (디코딩 한 번).
    """

    def __init__(self, source: str, jpeg_quality: int = 80):
        super().__init__(daemon=True)
        self.source = source
        self.jpeg_quality = jpeg_quality

        self.latest_jpeg: Optional[bytes] = None
        self.latest_at: float = 0.0
        self.width = 0
        self.height = 0
        self.fps = 0.0
        self.frames_grabbed = 0
        self.fail_count = 0
        self._stop = threading.Event()
        self._cap: Optional[cv2.VideoCapture] = None

    def _open(self) -> bool:
        try:
            url = _resolve_source(self.source)
        except Exception as e:
            print(f"[grabber] 소스 해석 실패 ({type(e).__name__}): {e}")
            return False
        cap = cv2.VideoCapture(url)
        if not cap.isOpened():
            print(f"[grabber] 스트림 열기 실패: {self.source}")
            cap.release()  # 실패한 핸들 즉시 해제 — 재시도 루프에서 누수 방지
            return False
        self._cap = cap
        self.width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        self.height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        self.fps = cap.get(cv2.CAP_PROP_FPS) or 30
        print(f"[grabber] 스트림 연결: {self.width}x{self.height} @ {self.fps:.1f}fps")
        return True

    def stop(self) -> None:
        self._stop.set()

    def _run_inner(self) -> None:
        """실제 캡처 루프. 어떤 예외도 _run_inner 안에서 핸들링."""
        encode_params = [int(cv2.IMWRITE_JPEG_QUALITY), self.jpeg_quality]

        # 시작 단계 — 소스 열릴 때까지 재시도 (무한 — _stop 신호로만 종료)
        while not self._stop.is_set() and not self._open():
            print("[grabber] 30초 후 재시도")
            for _ in range(30):
                if self._stop.is_set():
                    return
                time.sleep(1)

        # 메인 루프
        while not self._stop.is_set():
            assert self._cap is not None
            try:
                ret, frame = self._cap.read()
            except Exception as e:
                print(f"[grabber] read 예외 ({type(e).__name__}): {e}")
                ret, frame = False, None
            if not ret:
                self.fail_count += 1
                if self.fail_count >= 5:
                    print("[grabber] 5회 연속 read 실패 — 스트림 재오픈 시도")
                    try:
                        self._cap.release()
                    except Exception:
                        pass
                    time.sleep(3)
                    # 재오픈도 죽지 않게 재시도 루프
                    while not self._stop.is_set() and not self._open():
                        print("[grabber] 재오픈 실패 — 15초 후 재시도")
                        for _ in range(15):
                            if self._stop.is_set():
                                return
                            time.sleep(1)
                    self.fail_count = 0
                continue
            self.fail_count = 0
            try:
                ok, buf = cv2.imencode(".jpg", frame, encode_params)
                if ok:
                    self.latest_jpeg = buf.tobytes()
                    self.latest_at = time.time()
                    self.frames_grabbed += 1
            except Exception as e:
                print(f"[grabber] encode 예외: {e}")

    def run(self) -> None:
        try:
            self._run_inner()
        except Exception as e:
            print(f"[grabber] 예상치 못한 예외로 워커 종료 ({type(e).__name__}): {e}")
        finally:
            if self._cap is not None:
                try:
                    self._cap.release()
                except Exception:
                    pass


# ── FastAPI 앱 ─────────────────────────────────────────────────────────────
BOUNDARY = "frame"


def build_app(camera_id: str, source: str) -> FastAPI:
    grabber = FrameGrabber(source=source)
    started_at = time.time()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        grabber.start()
        # 첫 프레임 대기 (최대 30초)
        deadline = time.time() + 30
        # (fail_count 는 5회 read 실패마다 0 으로 리셋되므로 임계값 기반 조기탈출은
        #  불가능 — dead source 는 30초 deadline 으로만 종료. /health 는 프레임 나이로 판정.)
        while grabber.latest_jpeg is None and time.time() < deadline:
            time.sleep(0.2)
        if grabber.latest_jpeg is None:
            print(f"[edge:{camera_id}] 첫 프레임을 30초 안에 받지 못했습니다.")
        else:
            print(f"[edge:{camera_id}] 첫 프레임 도착 — /stream 서비스 가능")
        yield
        grabber.stop()
        grabber.join(timeout=2)

    app = FastAPI(title=f"edge-streamer/{camera_id}", lifespan=lifespan)
    # 브라우저에서 <img>·fetch·Fabric.fromURL 등으로 /snapshot.jpg 를 가져올 수
    # 있도록 GET 전반 CORS 허용. 엣지는 읽기 전용 + 영상 데이터만 제공이라
    # wildcard 가 안전 범위.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["GET"],
        allow_headers=["*"],
    )

    def _mjpeg_generator():
        """
        새 프레임이 있으면 즉시, 없으면 1초마다 stale 프레임을 다시 보내
        클라이언트(cv2 ffmpeg backend 등) 의 stream timeout 을 회피한다.
        """
        last_sent_at = 0.0
        last_yield_wall = 0.0
        KEEPALIVE_INTERVAL = 1.0  # 새 프레임 없을 때 같은 프레임 재전송 간격

        while True:
            if grabber.latest_jpeg is None:
                time.sleep(0.05)
                continue

            now = time.time()
            new_frame = grabber.latest_at > last_sent_at
            if not new_frame and (now - last_yield_wall) < KEEPALIVE_INTERVAL:
                time.sleep(0.01)
                continue

            jpeg = grabber.latest_jpeg
            last_sent_at = grabber.latest_at
            last_yield_wall = now
            yield (b"--" + BOUNDARY.encode() + b"\r\n"
                   b"Content-Type: image/jpeg\r\n"
                   b"Content-Length: " + str(len(jpeg)).encode() + b"\r\n\r\n"
                   + jpeg + b"\r\n")

    @app.get("/stream")
    def stream():
        return StreamingResponse(
            _mjpeg_generator(),
            media_type=f"multipart/x-mixed-replace; boundary={BOUNDARY}",
            headers={"Cache-Control": "no-cache", "Connection": "close"},
        )

    @app.get("/snapshot.jpg")
    def snapshot():
        if grabber.latest_jpeg is None:
            return Response(status_code=503, content=b"no frame yet")
        return Response(content=grabber.latest_jpeg, media_type="image/jpeg",
                        headers={"Cache-Control": "no-cache"})

    @app.get("/info")
    def info():
        return JSONResponse({
            "camera_id": camera_id,
            "source": source,
            "resolution": [grabber.width, grabber.height],
            "fps_source": round(grabber.fps, 1),
            "frames_grabbed": grabber.frames_grabbed,
            "fail_count": grabber.fail_count,
            "uptime_seconds": round(time.time() - started_at, 1),
        })

    @app.get("/health")
    def health():
        # 상태는 마지막 프레임 나이로 판정한다. fail_count 는 5회 read 실패마다
        # 재오픈 후 0 으로 리셋되므로 'down' 임계값(>=999)에 도달할 수 없었다 — 대신
        # 프레임이 30초 이상 끊기면(또는 한 번도 못 받았으면) down.
        age = time.time() - grabber.latest_at if grabber.latest_at else 999
        if age >= 30.0:
            return JSONResponse(
                {"status": "down", "last_frame_age_s": round(age, 2)}, status_code=503
            )
        status = "ok" if age < 5.0 else "degraded"
        return JSONResponse({"status": status, "last_frame_age_s": round(age, 2)})

    return app


# ── 엔트리포인트 ───────────────────────────────────────────────────────────
def main() -> None:
    parser = argparse.ArgumentParser("Edge MJPEG streamer (Raspberry Pi 호환)")
    parser.add_argument("--camera-id", required=True, help="카메라 ID (메인 cameras.json 의 id 와 일치)")
    parser.add_argument("--source", required=True,
                        help="YouTube URL / RTSP URL / 파일 경로 / USB 인덱스(0,1,...)")
    parser.add_argument("--host", default="0.0.0.0", help="바인드 주소 (기본 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8001, help="HTTP 포트 (기본 8001)")
    args = parser.parse_args()

    print(f"▶ [edge:{args.camera_id}] 스트리머 시작 → http://{args.host}:{args.port}")
    print(f"  source = {args.source}")

    app = build_app(camera_id=args.camera_id, source=args.source)
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
