import os
from dotenv import load_dotenv
from sqlalchemy import (
    create_engine,
    Column,
    Integer,
    String,
    DateTime,
    ForeignKey,
    Text,
)
from sqlalchemy.orm import sessionmaker, declarative_base
import datetime

load_dotenv()

DATABASE_URL = os.environ["DATABASE_URL"]

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine)
Base = declarative_base()


# --- Таблицы Django (oncall_*) - читаем/используем, но НЕ мигрируем отсюда ---


class Team(Base):
    __tablename__ = "oncall_team"
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)


class Engineer(Base):
    __tablename__ = "oncall_engineer"
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    email = Column(String, nullable=False)
    team_id = Column(Integer, ForeignKey("oncall_team.id"), nullable=False)
    escalation_order = Column(Integer, nullable=False)


class OnCallShift(Base):
    __tablename__ = "oncall_oncallshift"
    id = Column(Integer, primary_key=True)
    team_id = Column(Integer, ForeignKey("oncall_team.id"), nullable=False)
    engineer_id = Column(Integer, ForeignKey("oncall_engineer.id"), nullable=False)
    starts_at = Column(DateTime, nullable=False)
    ends_at = Column(DateTime, nullable=False)


# --- Таблицы alert_service - владеем сами, мигрируем через Alembic ---


class Incident(Base):
    __tablename__ = "incidents"

    id = Column(Integer, primary_key=True)
    idempotency_key = Column(String, unique=True, nullable=False)
    team_id = Column(Integer, ForeignKey("oncall_team.id"), nullable=False)
    severity = Column(String, nullable=False)  # critical / warning / info
    message = Column(Text, nullable=False)
    status = Column(
        String, default="open"
    )  # open / acknowledged / resolved / unacknowledged_critical
    current_escalation_level = Column(Integer, default=1)
    created_at = Column(DateTime, default=lambda: datetime.datetime.now(datetime.UTC))
    acknowledged_at = Column(DateTime, nullable=True)


class EscalationLog(Base):
    __tablename__ = "escalation_logs"

    id = Column(Integer, primary_key=True)
    incident_id = Column(Integer, ForeignKey("incidents.id"), nullable=False)
    escalation_level = Column(Integer, nullable=False)
    engineer_id = Column(Integer, ForeignKey("oncall_engineer.id"), nullable=False)
    notified_at = Column(DateTime, default=lambda: datetime.datetime.now(datetime.UTC))
