"""Lazy SQLAlchemy engine and session factory."""

from collections.abc import Iterator
from contextlib import contextmanager
from threading import Lock

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool


class Database:
    def __init__(self, url: str) -> None:
        self.url = url
        self._engine: Engine | None = None
        self._session_factory: sessionmaker[Session] | None = None
        self._lock = Lock()

    @property
    def engine(self) -> Engine:
        if self._engine is None:
            with self._lock:
                if self._engine is None:
                    options: dict[str, object] = {"pool_pre_ping": True}
                    if self.url.startswith("sqlite"):
                        options["connect_args"] = {"check_same_thread": False}
                        if ":memory:" in self.url:
                            options["poolclass"] = StaticPool
                    self._engine = create_engine(self.url, **options)
                    self._session_factory = sessionmaker(
                        bind=self._engine,
                        class_=Session,
                        expire_on_commit=False,
                    )
        return self._engine

    @property
    def session_factory(self) -> sessionmaker[Session]:
        _ = self.engine
        assert self._session_factory is not None
        return self._session_factory

    @contextmanager
    def session(self) -> Iterator[Session]:
        with self.session_factory() as session:
            yield session

    def check(self) -> None:
        with self.engine.connect() as connection:
            connection.execute(text("SELECT 1"))

    def dispose(self) -> None:
        if self._engine is not None:
            self._engine.dispose()
