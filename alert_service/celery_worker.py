import os
import datetime
import pika
from dotenv import load_dotenv
from celery import Celery
from database import SessionLocal, Team, Engineer, Incident, EscalationLog

load_dotenv()

celery_app = Celery(
    "alert_service",
    broker=os.environ["CELERY_BROKER_URL"],
    backend=os.environ["CELERY_BACKEND_URL"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
)

ESCALATION_TIMEOUT_SECONDS = int(os.environ.get("ESCALATION_TIMEOUT_SECONDS", 300))


def publish_incident_event(routing_key: str, message: str):
    """Публикуем событие в topic exchange - для 'живой трансляции' (например, дашборду),
    ОТДЕЛЬНО от механизма самих Celery-задач."""
    params = pika.URLParameters(os.environ["CELERY_BROKER_URL"])
    connection = pika.BlockingConnection(params)
    channel = connection.channel()
    channel.exchange_declare(exchange="incidents", exchange_type="topic")
    channel.basic_publish(exchange="incidents", routing_key=routing_key, body=message)
    connection.close()


@celery_app.task
def escalate_incident(incident_id: int, level: int):
    session = SessionLocal()
    try:
        incident = session.query(Incident).filter_by(id=incident_id).first()
        if incident is None:
            return {"error": "incident not found"}

        if incident.status in ("acknowledged", "resolved"):
            return {"status": incident.status, "already_processed": True}

        if level < incident.current_escalation_level:
            return {"status": "stale_escalation_call", "already_processed": True}

        existing_log = (
            session.query(EscalationLog)
            .filter_by(incident_id=incident_id, escalation_level=level)
            .first()
        )
        if existing_log is not None:
            return {"status": "already_notified", "already_processed": True}

        team = session.query(Team).filter_by(id=incident.team_id).first()
        engineer = (
            session.query(Engineer)
            .filter_by(team_id=team.id, escalation_order=level)
            .first()
        )

        if engineer is None:
            incident.status = "unacknowledged_critical"
            session.commit()
            team_name = team.name
            severity = incident.severity
            session.close()
            publish_incident_event(
                f"{team_name.lower()}.{severity}.exhausted",
                f"Incident #{incident_id}: цепочка эскалации исчерпана, никто не ответил!",
            )
            print(f"[incident={incident_id}] ЦЕПОЧКА ЭСКАЛАЦИИ ИСЧЕРПАНА")
            return {"status": "unacknowledged_critical"}

        engineer_name = engineer.name
        team_name = team.name
        severity = incident.severity

        log = EscalationLog(
            incident_id=incident_id, escalation_level=level, engineer_id=engineer.id
        )
        session.add(log)
        incident.current_escalation_level = level
        session.commit()
    finally:
        session.close()

    print(f"[incident={incident_id}] Уведомляю {engineer_name} (уровень {level})")
    publish_incident_event(
        f"{team_name.lower()}.{severity}",
        f"Incident #{incident_id} назначен на {engineer_name} (уровень {level})",
    )

    check_escalation.apply_async(
        args=[incident_id, level], countdown=ESCALATION_TIMEOUT_SECONDS
    )

    return {"status": "notified", "engineer": engineer_name, "level": level}


@celery_app.task
def check_escalation(incident_id: int, level: int):
    session = SessionLocal()
    try:
        incident = session.query(Incident).filter_by(id=incident_id).first()

        if incident.status in ("acknowledged", "resolved"):
            return {"status": "already_resolved", "escalated": False}
        if incident.current_escalation_level != level:
            return {"status": "already_escalated_further", "escalated": False}
    finally:
        session.close()

    escalate_incident.delay(incident_id, level + 1)
    return {"status": "escalating", "next_level": level + 1}
