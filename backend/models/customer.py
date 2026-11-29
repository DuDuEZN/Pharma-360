"""
Customer Model for Pharmacie 360 Backend
SQLAlchemy model for customers table
"""

from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Table,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base

if TYPE_CHECKING:
    from .category import Category
    from .sale import Sale


# Catégories de produits prises en charge pour un client assuré.
customer_insurance_categories = Table(
    "customer_insurance_categories",
    Base.metadata,
    Column(
        "customer_id",
        Integer,
        ForeignKey("customers.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "category_id",
        Integer,
        ForeignKey("categories.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)


class Customer(Base):
    """
    Customer model representing pharmacy customers

    Used for sales tracking and loyalty programs
    """

    __tablename__ = "customers"

    # Columns
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    contact: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    email: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)
    phone: Mapped[Optional[str]] = mapped_column(String(20), nullable=True, index=True)
    address: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    city: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    country: Mapped[Optional[str]] = mapped_column(String(50), default="Bénin", nullable=True)
    tax_id: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    loyalty_points: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # Assurance : la case "Assuré" déclenche la section Assurance.
    is_insured: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false", nullable=False
    )
    insurance_structure_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("insurance_structures.id", ondelete="SET NULL"),
        nullable=True, index=True,
    )
    employer_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("employers.id", ondelete="SET NULL"),
        nullable=True, index=True,
    )
    policy_number: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    member_number: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    coverage_rate: Mapped[float] = mapped_column(
        Numeric(5, 2), default=0, server_default="0", nullable=False
    )
    # Catégories exclues du remboursement. NULL = fiche historique utilisant
    # encore l'ancienne logique « catégories couvertes ». Une chaîne vide
    # signifie explicitement qu'aucune catégorie n'est exclue.
    uncovered_category_ids_csv: Mapped[Optional[str]] = mapped_column(
        Text, nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # Relationships
    sales: Mapped[list["Sale"]] = relationship(
        "Sale", back_populates="customer", foreign_keys="Sale.customer_id"
    )
    covered_categories: Mapped[list["Category"]] = relationship(
        secondary=customer_insurance_categories,
        lazy="selectin",
    )

    @property
    def covered_category_ids(self) -> list[int]:
        """Identifiants des catégories remboursées pour cet assuré."""
        return [category.id for category in self.covered_categories]

    @property
    def uncovered_categories_configured(self) -> bool:
        """Vrai si la fiche utilise la logique des catégories non couvertes."""
        return self.uncovered_category_ids_csv is not None

    @property
    def uncovered_category_ids(self) -> list[int]:
        """Identifiants des catégories exclues du remboursement."""
        if self.uncovered_category_ids_csv is None:
            return []
        values: list[int] = []
        for part in self.uncovered_category_ids_csv.split(","):
            text = part.strip()
            if text.isdigit():
                values.append(int(text))
        return values

    # Constraints
    __table_args__ = ({"comment": "Pharmacy customers for sales tracking"},)

    def __repr__(self) -> str:
        return f"<Customer(id={self.id}, name='{self.name}', loyalty_points={self.loyalty_points})>"

    @property
    def full_info(self) -> str:
        """Get full customer information"""
        info = f"{self.name}"
        if self.phone:
            info += f" ({self.phone})"
        if self.email:
            info += f" - {self.email}"
        return info
