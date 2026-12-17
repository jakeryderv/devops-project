import os
from collections.abc import Iterator
from datetime import UTC, datetime
from functools import cache

from sqlalchemy import URL, Engine, ForeignKey, UniqueConstraint, create_engine
from sqlalchemy.dialects.postgresql import JSONB, TIMESTAMP
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship


@cache
def get_engine() -> Engine:
    """Build the connection pool on first database use."""
    return create_engine(
        URL.create(
            "postgresql+psycopg",
            username="atlas",
            password=os.environ["POSTGRES_PASSWORD"],
            host=os.getenv("DB_HOST", "127.0.0.1"),
            port=int(os.getenv("DB_PORT", "55432")),
            database=os.getenv("DB_NAME", "atlas"),
        ),
        pool_pre_ping=True,
        pool_timeout=2,
        connect_args={"connect_timeout": 2, "options": "-c statement_timeout=5000"},
    )


def session() -> Iterator[Session]:
    with Session(get_engine()) as db:
        yield db


class Base(DeclarativeBase):
    pass


class Organization(Base):
    __tablename__ = "organizations"
    name: Mapped[str] = mapped_column(primary_key=True)


class Family(Base):
    __tablename__ = "model_families"
    name: Mapped[str] = mapped_column(primary_key=True)


class Task(Base):
    __tablename__ = "tasks"
    name: Mapped[str] = mapped_column(primary_key=True)


class Modality(Base):
    __tablename__ = "modalities"
    name: Mapped[str] = mapped_column(primary_key=True)


class Model(Base):
    __tablename__ = "models"
    __table_args__ = (UniqueConstraint("organization", "name"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    organization: Mapped[str] = mapped_column(ForeignKey("organizations.name"))
    family: Mapped[str | None] = mapped_column(ForeignKey("model_families.name"))
    description: Mapped[str]
    architecture: Mapped[str | None]
    license: Mapped[str | None]
    access: Mapped[str]
    specs: Mapped[dict] = mapped_column(JSONB)
    tasks: Mapped[list[Task]] = relationship(
        secondary="model_tasks", lazy="selectin", order_by=Task.name
    )
    channels: Mapped[list["Channel"]] = relationship(
        lazy="selectin", cascade="all, delete-orphan", order_by="Channel.modality"
    )
    source: Mapped["Source|None"] = relationship(lazy="joined", cascade="all, delete-orphan")


class ModelTask(Base):
    __tablename__ = "model_tasks"
    model_id: Mapped[int] = mapped_column(ForeignKey("models.id"), primary_key=True)
    task: Mapped[str] = mapped_column(ForeignKey("tasks.name"), primary_key=True)


class Channel(Base):
    __tablename__ = "model_modalities"
    model_id: Mapped[int] = mapped_column(ForeignKey("models.id"), primary_key=True)
    modality: Mapped[str] = mapped_column(ForeignKey("modalities.name"), primary_key=True)
    direction: Mapped[str] = mapped_column(primary_key=True)


class Source(Base):
    __tablename__ = "model_sources"
    model_id: Mapped[int] = mapped_column(ForeignKey("models.id"), primary_key=True)
    external_id: Mapped[str] = mapped_column(unique=True)
    url: Mapped[str]
    metadata_snapshot: Mapped[dict] = mapped_column(JSONB, deferred=True)
    retrieved_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), default=lambda: datetime.now(UTC)
    )


class DatasetUse(Base):
    """A dataset mention alone does not establish a training or testing role."""

    __tablename__ = "dataset_uses"
    model_id: Mapped[int] = mapped_column(
        ForeignKey("models.id", ondelete="CASCADE"), primary_key=True
    )
    dataset: Mapped[str] = mapped_column(primary_key=True, index=True)
    role: Mapped[str] = mapped_column(primary_key=True)


class Evaluation(Base):
    __tablename__ = "evaluations"
    id: Mapped[int] = mapped_column(primary_key=True)
    model_id: Mapped[int] = mapped_column(ForeignKey("models.id", ondelete="CASCADE"), index=True)
    dataset: Mapped[str] = mapped_column(index=True)
    task: Mapped[str]
    protocol: Mapped[dict[str, str]] = mapped_column(JSONB)
    scores: Mapped[dict[str, float]] = mapped_column(JSONB)
    origin: Mapped[str]
    url: Mapped[str]
