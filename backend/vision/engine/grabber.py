"""
스트림 프레임 그래버 — 백그라운드 스레드로 소스에서 계속 프레임을 읽어 최신 1장을
보관한다. 비전 런너의 추론 루프는 blocking `cap.read()` 대신 이 그래버의 최신 프레임만
집어가므로 GPU 가 프레임 수신/디코드를 기다리지 않는다 (캡처와 추론의 분리).

엣지(streamer.py)의 FrameGrabber 와 같은 패턴이지만, 여기서는 JPEG 인코딩 없이
원본 numpy 프레임(BGR)을 그대로 보관한다 (추론 입력용).

자가복구: read 가 연속 실패하면 cap 을 재오픈(YouTube 면 URL 재추출)하며 무한 재시도.
런너는 그래버의 프레임 나이(`age`)로 카메라 live/down 을 판정한다 — 단일 카메라가
잠시 끊겨도 런너 프로세스는 멈추지 않는다.
"""
from __future__ import annotations

import os
import threading
import time
from typing import Optional

import cv2


def _is_youtube(source: str) -> bool:
    return "youtube.com" in source or "youtu.be" in source


def resolve_stream_url(source: str) -> str:
    """YouTube 만 yt-dlp 로 실제 스트림 URL 추출. RTSP/HTTP MJPEG/파일은 그대로.

    yt-dlp 2026.03+ 의 YouTube JS 챌린지(n-sig)를 풀기 위해 deno + EJS 솔버
    (remote_components=ejs:github)를 사용한다. (streamer.py 와 동일 정책)
    """
    if _is_youtube(source):
        import yt_dlp  # 지연 import — RTSP/USB/파일만 쓰는 환경엔 불필요
        print(f"  [grabber] YouTube URL 추출: {source}")
        with yt_dlp.YoutubeDL({"format": "best[ext=mp4]/best", "quiet": True,
                               "remote_components": ["ejs:github"]}) as ydl:
            info = ydl.extract_info(source, download=False)
            return info.get("url") or info["formats"][-1]["url"]
    return source


class StreamGrabber(threading.Thread):
    """소스 1개를 계속 읽어 최신 numpy 프레임을 보관하는 데몬 스레드."""

    MAX_FAIL = 5  # 연속 read 실패 허용 횟수 → 초과 시 재오픈

    def __init__(self, source: str, name: str = "", decode_fps: float = 12.0):
        super().__init__(daemon=True)
        self.source = source
        self.cam_name = name or source
        # 디코드 상한(fps). 스트림은 grab() 으로 계속 비워 최신을 유지하되, JPEG 디코드
        # (retrieve)는 이 상한까지만 — 추론이 쓰지도 않을 프레임을 디코드하느라 GIL 을
        # 낭비하지 않게 한다. 0 이면 매 프레임 디코드(상한 없음).
        self._decode_interval = (1.0 / decode_fps) if decode_fps and decode_fps > 0 else 0.0

        self._lock = threading.Lock()
        self._latest: Optional["cv2.typing.MatLike"] = None
        self._latest_at: float = 0.0
        self._seq: int = 0                # 새 프레임마다 증가 (중복 처리 방지용)

        self.width = 0
        self.height = 0
        self.src_fps = 0.0
        self.frames_grabbed = 0
        self.connected = False

        self._stop = threading.Event()
        self._cap: Optional[cv2.VideoCapture] = None

    # ── 스트림 열기 ──────────────────────────────────────────────────────────
    def _open(self) -> bool:
        try:
            url = resolve_stream_url(self.source)
        except Exception as e:
            print(f"[grabber:{self.cam_name}] 소스 해석 실패 ({type(e).__name__}): {e}")
            return False
        if not url.startswith(("http://", "https://", "rtsp://")) and not os.path.exists(url):
            print(f"[grabber:{self.cam_name}] 소스를 찾을 수 없습니다: {url}")
            return False
        cap = cv2.VideoCapture(url)
        if not cap.isOpened():
            print(f"[grabber:{self.cam_name}] 스트림 열기 실패: {self.source}")
            cap.release()
            return False
        self._cap = cap
        self.width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        self.height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        self.src_fps = cap.get(cv2.CAP_PROP_FPS) or 30
        self.connected = True
        print(f"[grabber:{self.cam_name}] 연결: {self.width}x{self.height} @ {self.src_fps:.1f}fps")
        return True

    # ── 캡처 루프 ────────────────────────────────────────────────────────────
    def _run_inner(self) -> None:
        # 시작 — 열릴 때까지 무한 재시도 (_stop 으로만 종료)
        while not self._stop.is_set() and not self._open():
            self.connected = False
            print(f"[grabber:{self.cam_name}] 15초 후 재시도")
            for _ in range(15):
                if self._stop.is_set():
                    return
                time.sleep(1)

        def _reopen() -> bool:
            """cap 을 닫고 무한 재오픈. _stop 신호면 False(루프 종료) 반환."""
            self.connected = False
            try:
                self._cap.release()
            except Exception:
                pass
            time.sleep(2)
            while not self._stop.is_set() and not self._open():
                print(f"[grabber:{self.cam_name}] 재오픈 실패 — 10초 후 재시도")
                for _ in range(10):
                    if self._stop.is_set():
                        return False
                    time.sleep(1)
            return not self._stop.is_set()

        # grab 또는 retrieve 연속 실패 카운터 — 프레임이 실제로 저장될 때만 0 으로 리셋.
        # (grab 성공만으로 리셋하면 retrieve 가 계속 실패해도 재오픈이 안 걸려 무한 루프)
        fail = 0
        last_decode = 0.0
        while not self._stop.is_set():
            assert self._cap is not None
            # grab() 으로 다음 프레임을 가져오되 디코드는 하지 않는다 — 버퍼를 계속
            # 비워 최신 상태를 유지(저지연)하면서 JPEG 디코드 비용은 피한다.
            try:
                grabbed = self._cap.grab()
            except Exception as e:
                print(f"[grabber:{self.cam_name}] grab 예외 ({type(e).__name__}): {e}")
                grabbed = False

            if not grabbed:
                fail += 1
                if fail >= self.MAX_FAIL:
                    print(f"[grabber:{self.cam_name}] {self.MAX_FAIL}회 연속 grab 실패 — 재오픈")
                    if not _reopen():
                        return
                    fail = 0
                else:
                    time.sleep(0.05)   # busy-spin 방지
                continue

            # 디코드 상한 미만이면 디코드 생략. 짧은 sleep 으로 즉시-grab 소스(로컬 파일 등)
            # 에서의 busy-spin 을 막는다(네트워크 소스는 grab 이 소켓 I/O 로 알아서 페이싱).
            now = time.time()
            if (now - last_decode) < self._decode_interval:
                time.sleep(0.002)
                continue

            try:
                ret, frame = self._cap.retrieve()
            except Exception as e:
                print(f"[grabber:{self.cam_name}] retrieve 예외 ({type(e).__name__}): {e}")
                ret, frame = False, None
            if not ret or frame is None:
                # retrieve 실패도 연속되면(손상 JPEG 지속 등) 재오픈 — grab 만 성공하며
                # 프레임이 영영 안 나오는 무한 루프를 막는다.
                fail += 1
                if fail >= self.MAX_FAIL:
                    print(f"[grabber:{self.cam_name}] {self.MAX_FAIL}회 연속 retrieve 실패 — 재오픈")
                    if not _reopen():
                        return
                    fail = 0
                else:
                    time.sleep(0.02)
                continue

            fail = 0
            last_decode = now
            with self._lock:
                self._latest = frame
                self._latest_at = now
                self._seq += 1
                self.frames_grabbed += 1

    def run(self) -> None:
        try:
            self._run_inner()
        except Exception as e:
            print(f"[grabber:{self.cam_name}] 예상치 못한 예외로 종료 ({type(e).__name__}): {e}")
        finally:
            self.connected = False
            if self._cap is not None:
                try:
                    self._cap.release()
                except Exception:
                    pass

    # ── 외부 API ─────────────────────────────────────────────────────────────
    def read_latest(self) -> tuple[Optional["cv2.typing.MatLike"], float, int]:
        """(frame, latest_at, seq) 반환. frame 은 numpy(BGR) 또는 None(아직 없음).

        frame 참조는 안정적이다 — read() 가 매번 새 배열을 만들므로 그래버가 다음
        프레임으로 교체해도 반환된 배열은 그대로 유효(복사 불필요).
        """
        with self._lock:
            return self._latest, self._latest_at, self._seq

    def age(self) -> float:
        """마지막 프레임 이후 경과 초. 프레임이 한 번도 없으면 큰 값."""
        with self._lock:
            return (time.time() - self._latest_at) if self._latest_at else 1e9

    def stop(self) -> None:
        self._stop.set()
