# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

import uuid
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    PrimaryKeyConstraint,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.infrastructure.database import Base


class BaseModel(Base):
    """
    Abstract base model containing common columns for all tables.
    """

    __abstract__ = True

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        index=True,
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


class SoftDeleteMixin:
    """
    Mixin for tables that support soft deletion.
    """

    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )


# -----------------------------------------------------------------------------
# Core Identity & Multi-Tenancy
# -----------------------------------------------------------------------------


class TenantModel(BaseModel, SoftDeleteMixin):
    __tablename__ = "tenants"

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(
        String(255), nullable=False, unique=True, index=True
    )
    domain: Mapped[str | None] = mapped_column(
        String(255), nullable=True, unique=True, index=True
    )
    keycloak_realm: Mapped[str] = mapped_column(String(255), nullable=False)
    plan: Mapped[str] = mapped_column(String(50), nullable=False, default="free")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notify_channel_id: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # Relationships
    users: Mapped[list["UserModel"]] = relationship(
        "UserModel", back_populates="tenant"
    )
    roles: Mapped[list["RoleModel"]] = relationship(
        "RoleModel", back_populates="tenant"
    )
    tenant_plugins: Mapped[list["TenantPluginModel"]] = relationship(
        "TenantPluginModel", back_populates="tenant"
    )
    integrations: Mapped[list["TenantIntegrationModel"]] = relationship(
        "TenantIntegrationModel", back_populates="tenant"
    )


class UserModel(BaseModel, SoftDeleteMixin):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("tenant_id", "email", name="users_tenant_id_email_key"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    keycloak_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, unique=True, index=True
    )
    email: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    avatar_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    mattermost_user_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_login_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationships
    tenant: Mapped["TenantModel"] = relationship("TenantModel", back_populates="users")
    roles: Mapped[list["RoleModel"]] = relationship(
        "RoleModel",
        secondary="user_roles",
        primaryjoin="UserModel.id == user_roles.c.user_id",
        secondaryjoin="RoleModel.id == user_roles.c.role_id",
        backref="users",
    )


# -----------------------------------------------------------------------------
# Role-Based Access Control (RBAC)
# -----------------------------------------------------------------------------


class RoleModel(BaseModel, SoftDeleteMixin):
    __tablename__ = "roles"

    tenant_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    plugin_code_name: Mapped[str | None] = mapped_column(
        String(255), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_system_role: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    permissions: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    # Relationships
    tenant: Mapped[Optional["TenantModel"]] = relationship(
        "TenantModel", back_populates="roles"
    )


class UserRoleModel(BaseModel, SoftDeleteMixin):
    __tablename__ = "user_roles"
    __table_args__ = (
        UniqueConstraint("user_id", "role_id", name="user_roles_user_role_key"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("roles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    granted_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    granted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


# -----------------------------------------------------------------------------
# Plugin & Marketplace
# -----------------------------------------------------------------------------


class PluginModel(BaseModel, SoftDeleteMixin):
    __tablename__ = "plugins"

    code_name: Mapped[str] = mapped_column(
        String(255), nullable=False, unique=True, index=True
    )
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    version: Mapped[str] = mapped_column(String(50), nullable=False)
    icon_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    manifest_url: Mapped[str] = mapped_column(String(1024), nullable=False)
    author: Mapped[str] = mapped_column(String(255), nullable=False)
    license: Mapped[str] = mapped_column(String(50), nullable=False)
    homepage_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    is_official: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    download_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    published_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # ─── Enrichment fields (migration f1a2b3c4d5e6) ────────────────────
    category: Mapped[str] = mapped_column(
        String(100), nullable=False, default="Utilities", index=True
    )
    tags: Mapped[list[str]] = mapped_column(
        ARRAY(String()), nullable=True, default=list
    )
    screenshots: Mapped[list[Any] | None] = mapped_column(
        JSONB, nullable=True, default=list
    )
    """JSON array of screenshot URLs/paths."""
    long_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    credentials_schema: Mapped[list[Any] | None] = mapped_column(
        JSONB, nullable=True, default=list
    )
    """JSON array of CredentialFieldSchema dicts."""

    # Relationships
    tenant_plugins: Mapped[list["TenantPluginModel"]] = relationship(
        "TenantPluginModel", back_populates="plugin"
    )


class TenantPluginModel(BaseModel, SoftDeleteMixin):
    __tablename__ = "tenant_plugins"
    __table_args__ = (
        UniqueConstraint("tenant_id", "plugin_id", name="uq_tenant_plugin"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    plugin_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("plugins.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(String(50), nullable=False)
    installed_version: Mapped[str] = mapped_column(String(50), nullable=False)
    config_override: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    install_error_log: Mapped[str | None] = mapped_column(Text, nullable=True)
    installed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    installed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    install_task_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    upgrade_task_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )

    # ─── Install tracking (migration f1a2b3c4d5e6) ───────────────────────
    install_steps_log: Mapped[list[Any] | None] = mapped_column(
        JSONB, nullable=True, default=list
    )
    """
    JSON array of install step logs.
    Format: [{"step": "database", "status": "DONE", "at": "ISO8601", "message": null}]
    """
    credential_ids: Mapped[list[Any] | None] = mapped_column(
        JSONB, nullable=True, default=list
    )
    """
    JSON array of n8n credential IDs created during install.
    Used for rollback on uninstall.
    Format: [{"id": "n8n-cred-id", "name": "tenant_{id}_{key}"}]
    """

    # Relationships
    tenant: Mapped["TenantModel"] = relationship(
        "TenantModel", back_populates="tenant_plugins"
    )
    plugin: Mapped["PluginModel"] = relationship(
        "PluginModel", back_populates="tenant_plugins"
    )


class TenantIntegrationModel(BaseModel, SoftDeleteMixin):
    __tablename__ = "tenant_integrations"

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    config: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    # Relationships
    tenant: Mapped["TenantModel"] = relationship(
        "TenantModel", back_populates="integrations"
    )


# -----------------------------------------------------------------------------
# Audit & AI Command
# -----------------------------------------------------------------------------


class AuditLogModel(BaseModel, SoftDeleteMixin):
    __tablename__ = "audit_logs"

    tenant_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    actor_type: Mapped[str] = mapped_column(String(50), nullable=False)
    action: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    resource_type: Mapped[str] = mapped_column(String(50), nullable=False)
    resource_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    details: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[str] = mapped_column(String(50), nullable=False)
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)


class AICommandModel(BaseModel, SoftDeleteMixin):
    __tablename__ = "ai_commands"

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    issued_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    dsl_version: Mapped[str] = mapped_column(String(50), nullable=False)
    raw_input: Mapped[str | None] = mapped_column(Text, nullable=True)
    parsed_dsl: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    action: Mapped[str] = mapped_column(String(255), nullable=False)
    effect: Mapped[str] = mapped_column(String(50), nullable=False)
    parameters: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    dry_run_result: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    approved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    second_approver_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    mattermost_message_id: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )
    approval_deadline: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    execution_result: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB, nullable=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    executed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class AISessionModel(BaseModel, SoftDeleteMixin):
    """Phiên chat Proteus AI của 1 user trong 1 tenant (memory server-side)."""

    __tablename__ = "ai_sessions"

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title: Mapped[str | None] = mapped_column(String(255), nullable=True)


class AIMessageModel(BaseModel, SoftDeleteMixin):
    """1 turn chat (user/assistant/system) thuộc 1 ai_session."""

    __tablename__ = "ai_messages"

    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ai_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    command_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    citations: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB, nullable=True)


class PluginSchemaMigrationModel(Base):
    __tablename__ = "plugin_schema_migrations"
    __table_args__ = (
        PrimaryKeyConstraint(
            "tenant_id", "plugin_id", "version", name="pk_plugin_schema_migrations"
        ),
        Index(
            "idx_plugin_schema_migrations_tenant_plugin",
            "tenant_id",
            "plugin_id",
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    plugin_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("plugins.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version: Mapped[str] = mapped_column(String(50), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    applied_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class DataSnapshotModel(Base):
    """Lưu vết bất biến (append-only) các snapshot kết xuất dữ liệu của tenant."""

    __tablename__ = "data_snapshots"
    __table_args__ = (
        Index("idx_data_snapshots_tenant_created", "tenant_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        index=True,
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    path: Mapped[str] = mapped_column(String(512), nullable=False)
    checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    format: Mapped[str] = mapped_column(String(16), nullable=False)
    tables: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AIAgentTemplateModel(BaseModel):
    """Template trợ lý AI theo tenant (Gems: system prompt + RAG collections + allowed actions)."""

    __tablename__ = "ai_agent_templates"
    __table_args__ = (
        UniqueConstraint("tenant_id", "slug", name="uq_ai_agent_templates_tenant_slug"),
        Index("idx_ai_agent_templates_tenant_active", "tenant_id", "is_active"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    slug: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    system_prompt: Mapped[str] = mapped_column(Text, nullable=False)
    collection_ids: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list
    )
    allowed_actions: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list
    )
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )


class DataConsentModel(BaseModel):
    """Nhật ký sự đồng ý xử lý dữ liệu cá nhân theo Nghị định 13/2023."""

    __tablename__ = "data_consents"
    __table_args__ = (
        Index("idx_data_consents_tenant_email", "tenant_id", "subject_email"),
        Index("idx_data_consents_tenant_status", "tenant_id", "status"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    subject_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    subject_email: Mapped[str] = mapped_column(String(255), nullable=False)
    subject_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    purpose: Mapped[str] = mapped_column(String(255), nullable=False)
    data_classification: Mapped[str] = mapped_column(
        String(32), nullable=False, default="CONFIDENTIAL"
    )
    legal_basis: Mapped[str] = mapped_column(
        String(100), nullable=False, default="CONSENT_ND13_2023"
    )
    policy_version: Mapped[str] = mapped_column(
        String(50), nullable=False, default="1.0"
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="GRANTED")
    granted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    withdrawn_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    withdrawn_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)


class DSARRequestModel(BaseModel):
    """Lịch sử thực thi quyền chủ thể dữ liệu (DSAR: Ẩn danh / Xóa dữ liệu cá nhân)."""

    __tablename__ = "dsar_requests"
    __table_args__ = (
        Index("idx_dsar_requests_tenant_created", "tenant_id", "created_at"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    target_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    subject_email_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    request_type: Mapped[str] = mapped_column(
        String(32), nullable=False, default="ANONYMIZE"
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="COMPLETED")
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    requested_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    affected_tables: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list
    )
    summary: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class NotificationModel(BaseModel):
    """Thông báo & Hộp thư Phê duyệt HITL trong ứng dụng (Persistent + FORCE RLS)."""

    __tablename__ = "notifications"
    __table_args__ = (
        Index("idx_notifications_tenant_created", "tenant_id", "created_at"),
        Index(
            "idx_notifications_tenant_user_read",
            "tenant_id",
            "user_id",
            "is_read",
        ),
        Index(
            "uq_notifications_tenant_dedup",
            "tenant_id",
            "dedup_key",
            unique=True,
            postgresql_where=text("dedup_key IS NOT NULL"),
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    target_role: Mapped[str | None] = mapped_column(String(100), nullable=True)
    category: Mapped[str] = mapped_column(String(32), nullable=False, default="SYSTEM")
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="info")
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    action_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    action_payload: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict
    )
    action_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="NONE"
    )
    dedup_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    read_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    acted_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    acted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class SLAEventModel(BaseModel):
    """Theo dõi trạng thái & cảnh báo SLA cho tất cả plugin (FORCE RLS)."""

    __tablename__ = "sla_events"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "plugin_code",
            "table_name",
            "record_id",
            name="uq_sla_events_tenant_record",
        ),
        Index(
            "idx_sla_events_tenant_plugin_status",
            "tenant_id",
            "plugin_code",
            "status",
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    plugin_code: Mapped[str] = mapped_column(String(100), nullable=False)
    table_name: Mapped[str] = mapped_column(String(100), nullable=False)
    record_id: Mapped[str] = mapped_column(String(128), nullable=False)
    priority: Mapped[str | None] = mapped_column(String(32), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    resolve_hours: Mapped[float] = mapped_column(Float, nullable=False)
    elapsed_hours: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    warning_threshold_pct: Mapped[int] = mapped_column(
        Integer, nullable=False, default=80
    )
    escalate_to_role: Mapped[str | None] = mapped_column(String(100), nullable=True)
    due_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    notified_warning_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    notified_breach_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class PushSubscriptionModel(BaseModel):
    """Đăng ký thiết bị nhận Web Push PWA (VAPID + FORCE RLS theo tenant)."""

    __tablename__ = "push_subscriptions"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "user_id",
            "endpoint",
            name="uq_push_subscriptions_tenant_user_endpoint",
        ),
        Index(
            "idx_push_subscriptions_tenant_active",
            "tenant_id",
            "is_active",
        ),
        Index(
            "idx_push_subscriptions_tenant_user",
            "tenant_id",
            "user_id",
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    endpoint: Mapped[str] = mapped_column(Text, nullable=False)
    p256dh: Mapped[str] = mapped_column(String(255), nullable=False)
    auth: Mapped[str] = mapped_column(String(255), nullable=False)
    user_agent: Mapped[str | None] = mapped_column(String(512), nullable=True)
    device_label: Mapped[str | None] = mapped_column(String(120), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_pushed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    failure_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
