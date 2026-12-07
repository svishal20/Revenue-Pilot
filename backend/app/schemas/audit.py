from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.enums import ActorType


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    actor_type: ActorType
    actor_id: str | None
    event_type: str
    entity_type: str
    entity_id: str | None
    request_id: str | None
    metadata_json: dict
    created_at: datetime
