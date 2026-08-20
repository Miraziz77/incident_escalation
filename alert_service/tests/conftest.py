import os

os.environ["DATABASE_URL"] = "postgresql://postgres:root@localhost:5433/incident_escalation_test"
os.environ["CELERY_BROKER_URL"] = "amqp://guest:guest@localhost:5672/%2F"
os.environ["CELERY_BACKEND_URL"] = "redis://localhost:6379/4"
os.environ["ESCALATION_TIMEOUT_SECONDS"] = "300"

import pytest
from sqlalchemy import text
from fastapi.testclient import TestClient

from database import Base, engine, SessionLocal, Team, Engineer, Incident, EscalationLog
import main
import celery_worker
from celery_worker import celery_app

celery_app.conf.task_always_eager = True
celery_app.conf.task_eager_propagates = True


@pytest.fixture(autouse=True)
def mock_rabbitmq_publish(monkeypatch):
    monkeypatch.setattr(celery_worker, "publish_incident_event", lambda *a, **kw: None)


@pytest.fixture(scope="session", autouse=True)
def setup_database():
    with engine.begin() as conn:
        conn.execute(
            text("""
            CREATE TABLE IF NOT EXISTS oncall_team (
                id SERIAL PRIMARY KEY,
                name VARCHAR NOT NULL
            )
        """)
        )
        conn.execute(
            text("""
            CREATE TABLE IF NOT EXISTS oncall_engineer (
                id SERIAL PRIMARY KEY,
                name VARCHAR NOT NULL,
                email VARCHAR NOT NULL,
                team_id INTEGER NOT NULL REFERENCES oncall_team(id),
                escalation_order INTEGER NOT NULL
            )
        """)
        )

    Base.metadata.create_all(
        bind=engine, tables=[Incident.__table__, EscalationLog.__table__]
    )
    yield
    Base.metadata.drop_all(
        bind=engine, tables=[EscalationLog.__table__, Incident.__table__]
    )
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS oncall_engineer"))
        conn.execute(text("DROP TABLE IF EXISTS oncall_team"))


@pytest.fixture(autouse=True)
def clean_tables():
    yield
    session = SessionLocal()
    session.query(EscalationLog).delete()
    session.query(Incident).delete()
    session.query(Engineer).delete()
    session.query(Team).delete()
    session.commit()
    session.close()


@pytest.fixture
def client():
    return TestClient(main.app)


@pytest.fixture
def team_with_engineers():
    session = SessionLocal()
    team = Team(name="Payments")
    session.add(team)
    session.commit()

    names = ["Алиса", "Борис", "Вера"]
    for i, name in enumerate(names, start=1):
        session.add(
            Engineer(
                name=name,
                email=f"{name.lower()}@mail.com",
                team_id=team.id,
                escalation_order=i,
            )
        )
    session.commit()

    team_id = team.id
    session.close()
    return team_id
