"""헬스 체크 라우터."""
from fastapi import APIRouter

from backend.core.db import engine

router = APIRouter(prefix="/api/v2", tags=["health"])


@router.get("/health")
def health_check():
    return {
        "status": "ok",
        "service": "ML Analytics Backend",
        "db_engine": str(engine.url).split(":")[0],
    }
