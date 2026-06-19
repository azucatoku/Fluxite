"""
cameras.json 쓰기 직렬화 — cameras 라우터와 sites 라우터가 같은 파일을 변경하므로
프로세스 전역 락 하나를 공유해야 한다. 락이 라우터마다 따로면 카메라 변경과 사이트 변경이
겹쳐 read-modify-write lost update 가 난다 (os.replace 는 파일 교체만 atomic).
"""
import functools
import threading

from fastapi import HTTPException, status

from backend.core.config import AppConfig, save_config

# 두 라우터가 import 해서 공유하는 단일 락.
_config_lock = threading.Lock()


def with_config_lock(fn):
    """변경 핸들러를 _config_lock 으로 직렬화. functools.wraps 로 시그니처를 보존해
    FastAPI 의 의존성/바디 파싱이 그대로 동작한다.

    ⚠️ **동기(def) 핸들러 전용.** async def 에 쓰면 wrapper 가 코루틴을 await 없이 반환해
    락이 즉시 풀려 직렬화가 무력화된다. async 핸들러는 `with _config_lock:` 을 직접 쓸 것."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        with _config_lock:
            return fn(*args, **kwargs)
    return wrapper


def commit(cfg: AppConfig) -> None:
    """cameras.json 저장. Pydantic 검증 실패 → 422."""
    try:
        save_config(cfg)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))
