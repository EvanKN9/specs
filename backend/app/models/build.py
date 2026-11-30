"""Saved PC builds and their selected catalog components."""

from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, Numeric, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..db.base import Base
from .component import Component


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Build(Base):
    """A user's saved, potentially partial component selection."""

    __tablename__ = "builds"
    __table_args__ = (
        UniqueConstraint("owner_id", "source_client_id", name="uq_builds_owner_source_client"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    workload: Mapped[str | None] = mapped_column(String(64), nullable=True)
    budget: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    source_client_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )
    items: Mapped[list["BuildItem"]] = relationship(
        back_populates="build",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class BuildItem(Base):
    """One selected component for a build category."""

    __tablename__ = "build_items"
    __table_args__ = (
        UniqueConstraint("build_id", "category", name="uq_build_items_build_category"),
        CheckConstraint("quantity > 0", name="ck_build_items_positive_quantity"),
    )

    build_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("builds.id", ondelete="CASCADE"), primary_key=True
    )
    component_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("components.id"), nullable=False)
    category: Mapped[str] = mapped_column(String(32), primary_key=True, nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    build: Mapped[Build] = relationship(back_populates="items")
    component: Mapped[Component] = relationship()
