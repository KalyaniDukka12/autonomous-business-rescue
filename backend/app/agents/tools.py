from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.domain_models import AuditLog


def audit(db: Session, agent: str, action: str, details: dict, incident_id: str | None = None) -> None:
    db.add(AuditLog(incident_id=incident_id, agent=agent, action=action, details=details,
                    created_at=datetime.now(timezone.utc)))
    db.commit()
