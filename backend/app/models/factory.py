from sqlalchemy import Column, Integer, String, DateTime, Boolean
from sqlalchemy.orm import declared_attr, relationship
from sqlalchemy.sql import func

from app.database.connection import Base


class Factory(Base):
    __tablename__ = "factories"

    id = Column(Integer, primary_key=True, index=True)

    name = Column(String(150), nullable=False)

    location = Column(String(200), nullable=True)

    is_active = Column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true"
    )

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )


class FactoryNameMixin:
    """Gives a model with a factory_id its factory's current name.

    Works for deactivated factories too. Lists should load it with
    joinedload(Model.factory) to avoid one query per row.
    """

    @declared_attr
    def factory(cls):
        return relationship(Factory, viewonly=True)

    @property
    def factory_name(self) -> str:
        return self.factory.name
