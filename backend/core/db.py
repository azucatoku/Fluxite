"""
SQLAlchemy engine + session 팩토리.

분석 트랙 (FastAPI v2, archiver ETL, ML 적재) 전체가 이 모듈을 통해 PG에 접근한다.
실시간 트랙(vision/metrics)은 PG에 접근하지 않으므로 의존하지 않음.

DB 접속 정보는 .env로만 받는다. 기본 비밀번호를 더 이상 부여하지 않음 (보안).
"""
import os
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from dotenv import load_dotenv

load_dotenv()


def _build_url() -> str:
    user = os.getenv("DB_USER", "postgres")
    pwd  = os.getenv("DB_PASS")
    host = os.getenv("DB_HOST", "localhost")
    port = os.getenv("DB_PORT", "5432")
    name = os.getenv("DB_NAME", "traffic_monitor")

    if not pwd:
        raise RuntimeError(
            "DB_PASS 환경변수가 비어 있습니다. .env 파일을 만들고 DB_PASS를 설정하세요. "
            ".env.example을 복사해서 시작하면 됩니다."
        )
    return f"postgresql://{user}:{pwd}@{host}:{port}/{name}"


SQLALCHEMY_DATABASE_URL = _build_url()

# 장기 운영 시 PG 의 idle timeout 으로 끊긴 connection 을 재사용하면 다음 query
# 가 OperationalError 로 실패한다. pool_pre_ping 으로 가져올 때마다 검증 +
# pool_recycle 로 1시간 지난 connection 은 강제 교체 — 발표 직전에 PG 연결이
# 통째로 죽는 일을 막는다.
engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    pool_pre_ping=True,
    pool_recycle=3600,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
