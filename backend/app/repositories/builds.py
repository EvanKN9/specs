"""Saved-build persistence operations."""

from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from ..models.build import Build, BuildItem
from ..models.component import Component, ComponentCategory


class BuildRepository:
    """Read and write saved builds without exposing cross-user records."""

    def _with_components(self, statement):
        return statement.options(selectinload(Build.items).joinedload(BuildItem.component))

    def list_for_owner(self, session: Session, owner_id: UUID) -> list[Build]:
        statement = self._with_components(
            select(Build).where(Build.owner_id == owner_id).order_by(Build.updated_at.desc(), Build.id)
        )
        return list(session.scalars(statement))

    def get_for_owner(self, session: Session, build_id: UUID, owner_id: UUID) -> Build | None:
        statement = self._with_components(select(Build).where(Build.id == build_id, Build.owner_id == owner_id))
        return session.scalar(statement)

    def count_for_owner(self, session: Session, owner_id: UUID) -> int:
        return session.scalar(select(func.count()).select_from(Build).where(Build.owner_id == owner_id)) or 0

    def get_for_import(self, session: Session, owner_id: UUID, source_client_id: str) -> Build | None:
        return session.scalar(
            select(Build).where(Build.owner_id == owner_id, Build.source_client_id == source_client_id)
        )

    def create(
        self,
        session: Session,
        *,
        owner_id: UUID,
        name: str,
        workload: str | None,
        budget: Decimal | None,
        components: dict[ComponentCategory, Component],
        source_client_id: str | None = None,
    ) -> Build:
        build = Build(
            owner_id=owner_id,
            name=name,
            workload=workload,
            budget=budget,
            source_client_id=source_client_id,
        )
        self.replace_components(build, components)
        session.add(build)
        session.flush()
        return build

    def replace_components(self, build: Build, components: dict[ComponentCategory, Component]) -> None:
        build.items.clear()
        for category, component in components.items():
            build.items.append(
                BuildItem(category=category.value, component_id=component.id, component=component, quantity=1)
            )

    def delete(self, session: Session, build: Build) -> None:
        session.delete(build)
        session.flush()
