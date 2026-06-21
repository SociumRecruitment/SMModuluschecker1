"""SQLAlchemy ORM models and database initialisation."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Integer,
    String,
    Text,
    UniqueConstraint,
    create_engine,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker


class Base(DeclarativeBase):
    pass


class SmsLog(Base):
    """Persistent record of every SMS send attempt."""

    __tablename__ = "sms_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    automation_type: Mapped[str] = mapped_column(String(64), nullable=False)
    candidate_id: Mapped[str] = mapped_column(String(128), nullable=False)
    job_id: Mapped[str] = mapped_column(String(128), nullable=False)
    consultant_id: Mapped[str] = mapped_column(String(128), nullable=False)
    phone: Mapped[str] = mapped_column(String(32), nullable=False)
    message_body: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    twilio_sid: Mapped[str | None] = mapped_column(String(64), nullable=True)
    twilio_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    vincere_activity_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Prevent re-sending the same automation to the same candidate for the same job
    __table_args__ = (
        UniqueConstraint(
            "automation_type",
            "candidate_id",
            "job_id",
            name="uq_sms_log_automation_candidate_job",
        ),
    )


def build_engine(database_url: str):
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    return create_engine(database_url, connect_args=connect_args, echo=False)


def init_db(database_url: str):
    """Create tables if they don't exist. Returns (engine, SessionLocal)."""
    engine = build_engine(database_url)
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    return engine, SessionLocal
