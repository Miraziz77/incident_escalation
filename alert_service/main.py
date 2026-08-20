import datetime
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from database import SessionLocal, Team, Incident
from celery_worker import escalate_incident

app = FastAPI()


class AlertRequest(BaseModel):
    idempotency_key: str
    team_name: str
    severity: str  # critical / warning / info
    message: str


@app.post("/alerts")
def receive_alert(request: AlertRequest):
    session = SessionLocal()
    try:
        # ИДЕМПОТЕНТНОСТЬ: система мониторинга может отправить один и тот же
        # алерт дважды (повтор из-за сетевого сбоя на её стороне) - не
        # плодим дублирующиеся инциденты и не запускаем эскалацию повторно
        existing = (
            session.query(Incident)
            .filter_by(idempotency_key=request.idempotency_key)
            .first()
        )
        if existing is not None:
            return {
                "incident_id": existing.id,
                "status": existing.status,
                "already_processed": True,
            }

        team = session.query(Team).filter_by(name=request.team_name).first()
        if team is None:
            raise HTTPException(
                status_code=404, detail=f"Команда '{request.team_name}' не найдена"
            )

        incident = Incident(
            idempotency_key=request.idempotency_key,
            team_id=team.id,
            severity=request.severity,
            message=request.message,
            status="open",
            current_escalation_level=1,
        )
        session.add(incident)
        try:
            session.commit()
        except IntegrityError:
            session.rollback()
            raise HTTPException(status_code=409, detail="Гонка при создании инцидента")

        incident_id = incident.id
    finally:
        session.close()

    escalate_incident.delay(incident_id, 1)

    return {"incident_id": incident_id, "status": "open", "already_processed": False}


@app.post("/incidents/{incident_id}/ack")
def acknowledge_incident(incident_id: int):
    session = SessionLocal()
    try:
        incident = session.query(Incident).filter_by(id=incident_id).first()
        if incident is None:
            raise HTTPException(status_code=404, detail="Инцидент не найден")

        # ИДЕМПОТЕНТНОСТЬ: повторное подтверждение уже подтверждённого
        # инцидента - просто не делаем ничего, а не выдаём ошибку
        if incident.status == "acknowledged":
            return {
                "incident_id": incident_id,
                "status": "acknowledged",
                "already_processed": True,
            }
        if incident.status == "resolved":
            raise HTTPException(status_code=409, detail="Инцидент уже закрыт")

        incident.status = "acknowledged"
        incident.acknowledged_at = datetime.datetime.now(datetime.UTC)
        session.commit()

        return {
            "incident_id": incident_id,
            "status": "acknowledged",
            "already_processed": False,
        }
    finally:
        session.close()


@app.get("/incidents/{incident_id}")
def get_incident(incident_id: int):
    session = SessionLocal()
    try:
        incident = session.query(Incident).filter_by(id=incident_id).first()
        if incident is None:
            raise HTTPException(status_code=404, detail="Инцидент не найден")
        return {
            "incident_id": incident.id,
            "status": incident.status,
            "severity": incident.severity,
            "current_escalation_level": incident.current_escalation_level,
            "message": incident.message,
        }
    finally:
        session.close()
