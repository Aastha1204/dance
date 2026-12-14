import uuid
from datetime import datetime

from sqlalchemy import JSON, Boolean, ForeignKey, Index, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, UTCDateTime
from app.models.base import OrgMixin, SoftDeleteMixin, TimestampMixin, uuid_pk


class Organization(Base, TimestampMixin):
    __tablename__ = "organizations"
    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(200))
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Kolkata")
    settings: Mapped[dict] = mapped_column(JSON, default=dict)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class Branch(Base, OrgMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "branches"
    __table_args__ = (UniqueConstraint("organization_id", "code", name="uq_branch_org_code"),)
    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(120))
    code: Mapped[str] = mapped_column(String(20))
    city: Mapped[str | None] = mapped_column(String(120))
    address: Mapped[str | None] = mapped_column(Text)
    phone: Mapped[str | None] = mapped_column(String(32))
    email: Mapped[str | None] = mapped_column(String(200))
    manager_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("profiles.id", ondelete="SET NULL", use_alter=True, name="fk_branch_manager"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(20), default="active")
    opened_on: Mapped[str | None] = mapped_column(String(10))

    manager = relationship("Profile", foreign_keys=[manager_id], lazy="joined")


class Profile(Base, OrgMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "profiles"
    id: Mapped[uuid.UUID] = uuid_pk()
    auth_user_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)  # Supabase auth.users.id
    email: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(160))
    phone: Mapped[str | None] = mapped_column(String(32))
    role: Mapped[str] = mapped_column(String(32), index=True)  # primary role (see Role)
    job_title: Mapped[str | None] = mapped_column(String(120))
    primary_branch_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("branches.id", ondelete="SET NULL"))
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("departments.id", ondelete="SET NULL", use_alter=True, name="fk_profile_department")
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    password_hash: Mapped[str | None] = mapped_column(String(200))  # AUTH_PROVIDER=local only
    whatsapp_opt_in: Mapped[bool] = mapped_column(Boolean, default=False)
    skills: Mapped[list] = mapped_column(JSON, default=list)
    last_login_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    voice_token_hash: Mapped[str | None] = mapped_column(String(64), index=True)  # sha256 of the phone-shortcut token

    branch_roles = relationship("UserBranchRole", back_populates="profile", cascade="all, delete-orphan")


class UserBranchRole(Base, OrgMixin, TimestampMixin):
    __tablename__ = "user_branch_roles"
    __table_args__ = (UniqueConstraint("profile_id", "branch_id", "role", "department_id", name="uq_user_branch_role"),)
    id: Mapped[uuid.UUID] = uuid_pk()
    profile_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    branch_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("branches.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(32))
    department_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("departments.id", ondelete="CASCADE"))

    profile = relationship("Profile", back_populates="branch_roles")


class Department(Base, OrgMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "departments"
    __table_args__ = (UniqueConstraint("branch_id", "name", name="uq_department_branch_name"),)
    id: Mapped[uuid.UUID] = uuid_pk()
    branch_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("branches.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    category: Mapped[str] = mapped_column(String(40))
    description: Mapped[str | None] = mapped_column(Text)
    head_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="SET NULL"))

    head = relationship("Profile", foreign_keys=[head_id], lazy="joined")


class Client(Base, OrgMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "clients"
    __table_args__ = (Index("ix_clients_org_name", "organization_id", "name"),)
    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(200))
    company: Mapped[str | None] = mapped_column(String(200))
    phone: Mapped[str | None] = mapped_column(String(32))
    email: Mapped[str | None] = mapped_column(String(200))
    notes: Mapped[str | None] = mapped_column(Text)
