from database import SessionLocal, Incident, EscalationLog
from celery_worker import escalate_incident, check_escalation


def test_alert_idempotency(client, team_with_engineers):
    first = client.post(
        "/alerts",
        json={
            "idempotency_key": "alert-key-1",
            "team_name": "Payments",
            "severity": "critical",
            "message": "DB down",
        },
    )
    second = client.post(
        "/alerts",
        json={
            "idempotency_key": "alert-key-1",
            "team_name": "Payments",
            "severity": "critical",
            "message": "DB down",
        },
    )

    assert first.json()["already_processed"] is False
    assert second.json()["already_processed"] is True
    assert first.json()["incident_id"] == second.json()["incident_id"]

    session = SessionLocal()
    count = session.query(Incident).filter_by(idempotency_key="alert-key-1").count()
    session.close()
    assert count == 1


def test_ack_idempotency(client, team_with_engineers):
    response = client.post(
        "/alerts",
        json={
            "idempotency_key": "alert-key-2",
            "team_name": "Payments",
            "severity": "critical",
            "message": "DB down",
        },
    )
    incident_id = response.json()["incident_id"]

    first_ack = client.post(f"/incidents/{incident_id}/ack")
    second_ack = client.post(f"/incidents/{incident_id}/ack")

    assert first_ack.json()["already_processed"] is False
    assert second_ack.json()["already_processed"] is True


def test_full_escalation_chain_exhausts_without_ack(client, team_with_engineers):
    """Ключевой тест: eager-режим Celery выполняет countdown-задачи МГНОВЕННО,
    поэтому вся цепочка эскалации (3 уровня) провалится за один вызов API -
    без необходимости реально ждать 90 секунд."""
    response = client.post(
        "/alerts",
        json={
            "idempotency_key": "alert-key-3",
            "team_name": "Payments",
            "severity": "critical",
            "message": "Total outage",
        },
    )
    incident_id = response.json()["incident_id"]

    session = SessionLocal()
    incident = session.query(Incident).filter_by(id=incident_id).first()
    logs = (
        session.query(EscalationLog)
        .filter_by(incident_id=incident_id)
        .order_by(EscalationLog.escalation_level)
        .all()
    )
    session.close()

    assert incident.status == "unacknowledged_critical"
    assert incident.current_escalation_level == 3
    assert [log.escalation_level for log in logs] == [1, 2, 3]


def test_escalate_incident_skips_when_already_acknowledged(client, team_with_engineers):
    """Прямой unit-тест защиты идемпотентности: инцидент уже подтверждён -
    эскалация не должна ничего делать, даже если её всё равно вызвали."""
    session = SessionLocal()
    incident = Incident(
        idempotency_key="direct-test-1",
        team_id=team_with_engineers,
        severity="critical",
        message="test",
        status="acknowledged",
        current_escalation_level=1,
    )
    session.add(incident)
    session.commit()
    incident_id = incident.id
    session.close()

    result = escalate_incident(incident_id, 1)

    assert result["already_processed"] is True

    session = SessionLocal()
    logs_count = session.query(EscalationLog).filter_by(incident_id=incident_id).count()
    session.close()
    assert logs_count == 0


def test_check_escalation_does_not_escalate_after_ack(client, team_with_engineers):
    """Ack, случившийся МЕЖДУ escalate_incident и запланированной проверкой -
    check_escalation должен увидеть это и НЕ эскалировать дальше."""
    session = SessionLocal()
    incident = Incident(
        idempotency_key="direct-test-2",
        team_id=team_with_engineers,
        severity="critical",
        message="test",
        status="acknowledged",  # уже подтверждён к моменту проверки
        current_escalation_level=1,
    )
    session.add(incident)
    session.commit()
    incident_id = incident.id
    session.close()

    result = check_escalation(incident_id, 1)

    assert result["escalated"] is False
    assert result["status"] == "already_resolved"
