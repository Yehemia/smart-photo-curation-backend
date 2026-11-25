from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, DateTime, Float, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from apps.api.app.core.database import Base

if TYPE_CHECKING:
    from apps.api.app.models.face import Face


class Prediction(Base):
    __tablename__ = "predictions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    face_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("faces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    predicted_label: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    probabilities: Mapped[dict[str, float] | dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    classifier_version: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
        nullable=False,
    )

    face: Mapped[Face] = relationship(back_populates="predictions")
