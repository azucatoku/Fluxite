"""
Alembic 환경 설정.

DB URL 은 .env 의 DB_* 변수를 src.core.db 가 조립한 SQLALCHEMY_DATABASE_URL 을
재사용한다 (alembic.ini 의 sqlalchemy.url 값 무시).
target_metadata 는 src.core.models.Base.metadata — autogenerate 가 이 metadata 에
정의된 ORM 클래스와 실제 DB 스키마 차이를 비교해 migration 을 생성.
"""

from logging.config import fileConfig
import os
import sys

from sqlalchemy import engine_from_config, pool

from alembic import context

# 프로젝트 루트 (alembic.ini 가 루트에 있으므로 cwd 가 루트라고 가정해도 되지만 명시적으로)
_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if _root not in sys.path:
    sys.path.insert(0, _root)

# src.core.db 가 .env 를 읽어 URL 조립
from backend.core.db import SQLALCHEMY_DATABASE_URL  # noqa: E402
from backend.core.models import Base                  # noqa: E402

config = context.config
config.set_main_option("sqlalchemy.url", SQLALCHEMY_DATABASE_URL)

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            # compare_type=True 는 컬럼 타입 비교를 *켠다* (autogenerate 가 타입 변경을
            # 감지). Sprint 4 는 0/1 을 Integer 로 통일했으므로 현재는 drift 가 없다.
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
