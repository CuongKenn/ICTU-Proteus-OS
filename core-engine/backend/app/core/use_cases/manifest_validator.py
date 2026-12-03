# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# Core Domain — Manifest Validator Use Case
# Validate plugin manifest.yaml theo đặc tả v1.1.0.
# Plugin Manager gọi validator này ĐẦU TIÊN trước mọi bước install.
#
# Tham khảo: docs/plugin-manifest-spec.md

from __future__ import annotations

import logging
import re
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field, field_validator

from app.core.domain.exceptions import DSLInvalidParametersError
from app.core.domain.plugin_manifest import (
    VALID_PLUGIN_CATEGORIES,
    ManifestProcess,
    ManifestSLA,
)

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────
# REGEX & CONSTANTS
# ─────────────────────────────────────────────────────────────

# Kebab-case: chỉ chứa chữ thường, số và dấu '-'
_KEBAB_CASE_REGEX = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")

# Semantic Versioning: MAJOR.MINOR.PATCH (optional pre-release)
_SEMVER_REGEX = re.compile(
    r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-((?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*)"
    r"(?:\.(?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*))*))?"
    r"(?:\+([0-9a-zA-Z-]+(?:\.[0-9a-zA-Z-]+)*))?$"
)

# Các path hệ thống bị cấm cho ui_apps
_SYSTEM_PATHS: frozenset[str] = frozenset(
    {
        "/auth",
        "/api",
        "/chat",
        "/files",
        "/wiki",
        "/workflow",
        "/analytics",
        "/monitoring",
    }
)

# UI App path format: chỉ chứa chữ thường, số, dấu '-' và '/'
_APP_PATH_REGEX = re.compile(r"^/apps/[a-z0-9]+([a-z0-9/-]*[a-z0-9])?$")

# Required fields trong metadata (§3.1)
_REQUIRED_METADATA_FIELDS: tuple[str, ...] = (
    "name",
    "display_name",
    "version",
    "description",
    "author",
    "license",
)


# ─────────────────────────────────────────────────────────────
# MANIFEST ENTITY (output của validator)
# ─────────────────────────────────────────────────────────────


class WorkflowEntry(BaseModel):
    """Mô tả một workflow trong manifest."""

    # Định danh action cho generic dispatcher
    # POST /plugins/{code}/actions/{id}. Optional (fallback = stem của file).
    id: str | None = None
    file: str
    name: str
    description: str = ""
    trigger: str  # webhook | cron | manual
    cron_expression: str | None = None


class DashboardEntry(BaseModel):
    """Mô tả một dashboard trong manifest."""

    file: str
    name: str
    description: str = ""


class UIAppEntry(BaseModel):
    """Mô tả một UI App trong manifest."""

    file: str
    name: str
    path: str


class RoleEntry(BaseModel):
    """Mô tả một Role trong manifest."""

    name: str
    display_name: str | None = None
    description: str = ""
    permissions: list[str] = Field(default_factory=list)


class EventSubscriptionEntry(BaseModel):
    """Mô tả một event subscription trong manifest."""

    source_plugin: str
    event_types: list[str]
    handler_workflow: str


class EventPublicationEntry(BaseModel):
    """Mô tả một event publication trong manifest."""

    event_type: str
    description: str = ""
    payload_schema: dict[str, str] = Field(default_factory=dict)


class DependencySpec(BaseModel):
    """Mô tả dependency."""

    plugin: str
    reason: str = ""
    min_version: str | None = None


class CredentialFieldEntry(BaseModel):
    """Mô tả một trường credential trong manifest.credentials_schema."""

    key: str
    label: str
    type: Literal["string", "password", "number", "boolean", "select"] = "string"
    required: bool = True
    placeholder: str | None = None
    description: str | None = None
    default: str | int | bool | None = None
    options: list[str] | None = None
    credential_type_name: str | None = None


# ─────────────────────────────────────────────────────────────
# NGSI ENTRIES (Lớp 3 — Issue #828, #829)
# ─────────────────────────────────────────────────────────────

PROHIBITED_NGSI_COLUMNS: frozenset[str] = frozenset(
    {
        "cccd",
        "cmnd",
        "citizen_id",
        "national_id",
        "identity_card",
        "id_card_number",
        "ssn",
        "salary",
        "base_salary",
        "net_salary",
        "gross_salary",
        "bonus",
        "allowance",
        "deduction",
        "tax",
        "tax_id",
        "tax_code",
        "bank_account",
        "bank_name",
        "bank_number",
        "iban",
        "credit_card",
        "credit_card_info",
        "password",
        "password_hash",
        "hashed_password",
        "secret",
        "token",
        "api_key",
        "private_key",
        "access_pin_code",
        "dob",
        "date_of_birth",
        "phone",
        "personal_email",
        "address_detail",
        "medical_record",
        "fingerprint",
        "biometric",
    }
)

_PROHIBITED_NGSI_COLUMNS: frozenset[str] = PROHIBITED_NGSI_COLUMNS


class NGSIFieldEntry(BaseModel):
    column: str
    target: str
    type: Literal["Property", "Relationship", "GeoProperty"] = "Property"


class NGSIRelationshipEntry(BaseModel):
    column: str
    target: str
    entity_type: str
    id_pattern: str | None = None


class NGSIGeoAttributeEntry(BaseModel):
    column_lat: str | None = None
    column_lon: str | None = None
    column_geom: str | None = None
    target: str = "location"


class NGSIEntityEntry(BaseModel):
    table: str
    type: str
    id_pattern: str | None = None
    attributes: list[NGSIFieldEntry] = Field(default_factory=list)
    relationships: list[NGSIRelationshipEntry] = Field(default_factory=list)
    geo_attribute: NGSIGeoAttributeEntry | None = None


class NGSIEntry(BaseModel):
    entities: list[NGSIEntityEntry] = Field(default_factory=list)


class ManifestEntity(BaseModel):
    """
    Domain Entity cho Plugin Manifest (đã validate).

    Đây là output của ManifestValidator.
    Chứa toàn bộ thông tin đã parse và validate từ manifest.yaml.
    """

    # Metadata (§3.1)
    name: str
    display_name: str
    version: str
    description: str
    author: str
    license: str
    icon_url: str | None = None
    is_official: bool = False
    homepage_url: str | None = None
    category: str = "Utilities"
    """Danh mục plugin: phải thuộc VALID_PLUGIN_CATEGORIES."""
    tags: list[str] = Field(default_factory=list)
    screenshots: list[str] = Field(default_factory=list)
    long_description: str | None = None

    # Credentials Schema (§3.0)
    credentials_schema: list[CredentialFieldEntry] = Field(default_factory=list)
    """Danh sách các trường credentials cần thiết khi cài plugin."""

    # Database (§3.2)
    tables: list[str] = Field(default_factory=list)
    seed_file: str | None = None
    default_config: dict[str, Any] = Field(default_factory=dict)

    # Workflows (§3.3)
    workflows: list[WorkflowEntry] = Field(default_factory=list)

    # Dashboards (§3.4)
    dashboards: list[DashboardEntry] = Field(default_factory=list)

    # UI Apps (§3.5)
    ui_apps: list[UIAppEntry] = Field(default_factory=list)

    # Roles (§3.6)
    roles: list[RoleEntry] = Field(default_factory=list)

    # Event Subscriptions (§3.7)
    event_subscriptions: list[EventSubscriptionEntry] = Field(default_factory=list)

    # Event Publications
    event_publications: list[EventPublicationEntry] = Field(default_factory=list)

    # Dependencies
    dependencies_required: list[DependencySpec] = Field(default_factory=list)
    dependencies_optional: list[DependencySpec] = Field(default_factory=list)

    # NGSI-LD (Lớp 3)
    ngsi: NGSIEntry | None = None

    # Process & SLA (#901)
    process: ManifestProcess | None = None
    sla: ManifestSLA | None = None

    @field_validator("name")
    @classmethod
    def validate_name_format(cls, v: str) -> str:
        if not _KEBAB_CASE_REGEX.match(v):
            raise ValueError(
                f"Plugin name '{v}' phải ở dạng kebab-case "
                f"(chỉ chứa chữ thường, số và dấu '-')"
            )
        return v

    @field_validator("version")
    @classmethod
    def validate_version_format(cls, v: str) -> str:
        if not _SEMVER_REGEX.match(v):
            raise ValueError(
                f"Version '{v}' không đúng Semantic Versioning (MAJOR.MINOR.PATCH)"
            )
        return v


# ─────────────────────────────────────────────────────────────
# MANIFEST VALIDATOR USE CASE
# ─────────────────────────────────────────────────────────────


class ManifestValidator:
    """
    Use Case: Validate manifest.yaml của Plugin.

    Plugin Manager gọi validator này ĐẦU TIÊN trước mọi bước cài đặt.
    Nếu manifest không hợp lệ → raise DSLInvalidParametersError, dừng install.

    Validation rules (theo plugin-manifest-spec.md v1.1.0):
    1. Required fields: name, display_name, version, description, author, license
    2. name format: kebab-case (regex: ^[a-z0-9]+(-[a-z0-9]+)*$)
    3. version: Semantic Versioning (MAJOR.MINOR.PATCH)
    4. Table names: prefix phải khớp tên plugin (hr-module → prefix hr_)
    5. ui_apps[].path: bắt đầu /apps/, không trùng path hệ thống
    6. workflows[].trigger=cron → bắt buộc có cron_expression
    """

    def validate_yaml_string(self, yaml_content: str) -> ManifestEntity:
        """
        Parse và validate manifest từ YAML string.

        Args:
            yaml_content: Nội dung YAML dạng string.

        Returns:
            ManifestEntity đã validate.

        Raises:
            DSLInvalidParametersError: Nếu manifest không hợp lệ.
        """
        try:
            data = yaml.safe_load(yaml_content)
        except yaml.YAMLError as exc:
            raise DSLInvalidParametersError(
                f"manifest.yaml parse error: {exc}"
            ) from exc

        if not isinstance(data, dict):
            raise DSLInvalidParametersError(
                "manifest.yaml phải là một YAML mapping (dictionary)"
            )

        return self.validate(data)

    def validate(self, raw: dict[str, Any]) -> ManifestEntity:
        """
        Validate manifest data đã parse từ YAML.

        Args:
            raw: Dictionary đã parse từ YAML.

        Returns:
            ManifestEntity đã validate.

        Raises:
            DSLInvalidParametersError: Nếu manifest không hợp lệ.
        """
        errors: list[str] = []

        # ─── 1. Validate required metadata fields ───
        for field in _REQUIRED_METADATA_FIELDS:
            if field not in raw or not raw[field]:
                errors.append(f"Thiếu trường bắt buộc: '{field}'")

        if errors:
            raise DSLInvalidParametersError(
                "Manifest validation failed:\n" + "\n".join(f"  - {e}" for e in errors)
            )

        name: str = raw["name"]

        # ─── 2. Validate name format (kebab-case) ───
        if not _KEBAB_CASE_REGEX.match(name):
            errors.append(
                f"Plugin name '{name}' phải ở dạng kebab-case "
                f"(regex: ^[a-z0-9]+(-[a-z0-9]+)*$)"
            )

        # ─── 3. Validate version (SemVer) ───
        version = raw.get("version", "")
        if version and not _SEMVER_REGEX.match(version):
            errors.append(
                f"Version '{version}' không đúng Semantic Versioning (MAJOR.MINOR.PATCH)"
            )

        # ─── 4. Validate table name prefix ───
        # Plugin name hr-module → prefix hr_
        expected_prefix = name.split("-")[0] + "_"
        database_section = raw.get("database", {}) or {}
        tables = database_section.get("tables", []) or []
        for table_name in tables:
            if not isinstance(table_name, str):
                errors.append(f"Tên bảng '{table_name}' phải là chuỗi")
                continue
            if not table_name.startswith(expected_prefix):
                errors.append(
                    f"Tên bảng '{table_name}' phải có prefix '{expected_prefix}' "
                    f"(theo plugin-manifest-spec.md §3.2)"
                )

        # ─── 5. Validate ui_apps paths ───
        ui_apps_raw = raw.get("ui_apps", []) or []
        for idx, app in enumerate(ui_apps_raw):
            if not isinstance(app, dict):
                errors.append(f"ui_apps[{idx}]: phải là một object (dictionary)")
                continue
            app_path = app.get("path", "")
            if not app_path:
                errors.append(f"ui_apps[{idx}]: thiếu trường 'path'")
                continue

            # Path phải bắt đầu bằng /apps/
            if not app_path.startswith("/apps/"):
                errors.append(
                    f"ui_apps[{idx}].path '{app_path}' phải bắt đầu bằng '/apps/'"
                )

            # Path không được trùng path hệ thống
            normalized_path = app_path.rstrip("/").lower()
            for system_path in _SYSTEM_PATHS:
                if normalized_path == system_path or normalized_path.startswith(
                    system_path + "/"
                ):
                    errors.append(
                        f"ui_apps[{idx}].path '{app_path}' trùng với "
                        f"path hệ thống '{system_path}'"
                    )

            # Path format
            if app_path.startswith("/apps/") and not _APP_PATH_REGEX.match(app_path):
                errors.append(
                    f"ui_apps[{idx}].path '{app_path}' chỉ được chứa "
                    f"chữ thường, số, dấu '-' và '/'"
                )

        # ─── 6. Validate workflow cron trigger ───
        workflows_raw = raw.get("workflows", []) or []
        seen_wf_ids: set[str] = set()
        for idx, wf in enumerate(workflows_raw):
            if not isinstance(wf, dict):
                errors.append(f"workflows[{idx}]: phải là một object (dictionary)")
                continue
            trigger = wf.get("trigger", "")
            if trigger == "cron" and not wf.get("cron_expression"):
                errors.append(
                    f"workflows[{idx}]: trigger='cron' nhưng thiếu 'cron_expression'"
                )
            if trigger not in ("webhook", "cron", "manual", ""):
                errors.append(
                    f"workflows[{idx}]: trigger '{trigger}' không hợp lệ "
                    f"(phải là webhook, cron hoặc manual)"
                )
            # Validate workflow action id (dùng cho generic dispatcher
            # POST /plugins/{code}/actions/{id})
            wf_id = wf.get("id")
            if wf_id is not None:
                if not isinstance(wf_id, str) or not re.match(r"^[a-z0-9_-]+$", wf_id):
                    errors.append(
                        f"workflows[{idx}].id '{wf_id}' không hợp lệ "
                        f"(chỉ gồm chữ thường, số, '-' và '_')"
                    )
                elif wf_id in seen_wf_ids:
                    errors.append(
                        f"workflows[{idx}].id '{wf_id}' bị trùng "
                        f"(mỗi workflow cần id duy nhất trong plugin)"
                    )
                else:
                    seen_wf_ids.add(wf_id)

        # ─── 7. Validate credentials_schema ───
        creds_raw = raw.get("credentials_schema", []) or []
        if not isinstance(creds_raw, list):
            errors.append("credentials_schema phải là một danh sách (list)")
        else:
            valid_types = {"string", "password", "number", "boolean", "select"}
            for idx, cred in enumerate(creds_raw):
                if not isinstance(cred, dict):
                    errors.append(f"credentials_schema[{idx}]: phải là object")
                    continue
                if not cred.get("key"):
                    errors.append(f"credentials_schema[{idx}]: thiếu trường 'key'")
                if not cred.get("label"):
                    errors.append(f"credentials_schema[{idx}]: thiếu trường 'label'")
                cred_type = cred.get("type", "string")
                if cred_type not in valid_types:
                    errors.append(
                        f"credentials_schema[{idx}]: type '{cred_type}' không hợp lệ "
                        f"(phải là {', '.join(valid_types)})"
                    )
                if cred_type == "select" and not cred.get("options"):
                    errors.append(
                        f"credentials_schema[{idx}]: type='select' nhưng thiếu 'options'"
                    )

        # ─── 8. Validate category ───
        category = raw.get("category", "Utilities")
        if category not in VALID_PLUGIN_CATEGORIES:
            errors.append(
                f"category '{category}' không hợp lệ. "
                f"Phải là một trong: {', '.join(sorted(VALID_PLUGIN_CATEGORIES))}"
            )

        # ─── 9. Validate NGSI-LD (Lớp 3 — Issue #829) ───
        ngsi_raw = raw.get("ngsi")
        ngsi_entry: NGSIEntry | None = None
        if ngsi_raw is not None:
            if not isinstance(ngsi_raw, dict):
                errors.append("ngsi: phải là một object/dictionary")
            else:
                entities_raw = ngsi_raw.get("entities", [])
                if not isinstance(entities_raw, list):
                    errors.append("ngsi.entities: phải là danh sách (list)")
                else:
                    parsed_entities = []
                    for e_idx, entity in enumerate(entities_raw):
                        if not isinstance(entity, dict):
                            errors.append(f"ngsi.entities[{e_idx}]: phải là object")
                            continue
                        tbl = entity.get("table")
                        if not tbl:
                            errors.append(
                                f"ngsi.entities[{e_idx}]: thiếu trường 'table'"
                            )
                        elif tables and tbl not in tables:
                            errors.append(
                                f"ngsi.entities[{e_idx}]: table '{tbl}' không nằm trong database.tables của plugin"
                            )

                        etype = entity.get("type")
                        if not etype:
                            errors.append(
                                f"ngsi.entities[{e_idx}]: thiếu trường 'type'"
                            )

                        # Validate attributes
                        parsed_attrs = []
                        attrs_raw = entity.get("attributes", [])
                        if not isinstance(attrs_raw, list):
                            errors.append(
                                f"ngsi.entities[{e_idx}].attributes: phải là list"
                            )
                        else:
                            for a_idx, attr in enumerate(attrs_raw):
                                if not isinstance(attr, dict):
                                    errors.append(
                                        f"ngsi.entities[{e_idx}].attributes[{a_idx}]: phải là object"
                                    )
                                    continue
                                col = attr.get("column")
                                target = attr.get("target") or attr.get("name")
                                if not col:
                                    errors.append(
                                        f"ngsi.entities[{e_idx}].attributes[{a_idx}]: thiếu 'column'"
                                    )
                                elif str(col).lower() in _PROHIBITED_NGSI_COLUMNS:
                                    errors.append(
                                        f"ngsi.entities[{e_idx}]: column nhạy cảm '{col}' bị cấm chia sẻ qua NGSI-LD (L3-004)"
                                    )
                                if not target:
                                    errors.append(
                                        f"ngsi.entities[{e_idx}].attributes[{a_idx}]: thiếu 'target'"
                                    )
                                elif str(target).lower() in _PROHIBITED_NGSI_COLUMNS:
                                    errors.append(
                                        f"ngsi.entities[{e_idx}]: target nhạy cảm '{target}' bị cấm chia sẻ qua NGSI-LD (L3-004)"
                                    )
                                if col and target:
                                    attr_norm = dict(attr)
                                    attr_norm.setdefault("target", target)
                                    attr_norm.pop("name", None)
                                    parsed_attrs.append(NGSIFieldEntry(**attr_norm))

                        # Validate relationships
                        parsed_rels = []
                        rels_raw = entity.get("relationships", [])
                        if isinstance(rels_raw, list):
                            for r_idx, rel in enumerate(rels_raw):
                                if not isinstance(rel, dict):
                                    errors.append(
                                        f"ngsi.entities[{e_idx}].relationships[{r_idx}]: phải là object"
                                    )
                                    continue
                                rel_col = rel.get("column")
                                rel_target = rel.get("target")
                                rel_etype = rel.get("entity_type")
                                if not rel_col or not rel_target or not rel_etype:
                                    errors.append(
                                        f"ngsi.entities[{e_idx}].relationships[{r_idx}]: yêu cầu đủ 'column', 'target' và 'entity_type'"
                                    )
                                    continue
                                if (
                                    str(rel_col).lower() in _PROHIBITED_NGSI_COLUMNS
                                    or str(rel_target).lower()
                                    in _PROHIBITED_NGSI_COLUMNS
                                ):
                                    errors.append(
                                        f"ngsi.entities[{e_idx}]: relationship chứa trường nhạy cảm '{rel_col}'/'{rel_target}' bị cấm chia sẻ qua NGSI-LD (L3-004)"
                                    )
                                parsed_rels.append(NGSIRelationshipEntry(**rel))

                        # Validate geo_attribute
                        geo_entry = None
                        if entity.get("geo_attribute"):
                            geo_raw = entity["geo_attribute"]
                            if isinstance(geo_raw, dict):
                                geo_entry = NGSIGeoAttributeEntry(**geo_raw)

                        parsed_entities.append(
                            NGSIEntityEntry(
                                table=tbl or "",
                                type=etype or "",
                                id_pattern=entity.get("id_pattern"),
                                attributes=parsed_attrs,
                                relationships=parsed_rels,
                                geo_attribute=geo_entry,
                            )
                        )
                    ngsi_entry = NGSIEntry(entities=parsed_entities)

        # ─── 11. Validate optional process & sla blocks (#901) ───
        process_entry: ManifestProcess | None = None
        if raw.get("process") is not None:
            try:
                process_entry = ManifestProcess.model_validate(raw["process"])
            except Exception as exc:
                errors.append(f"process: cấu trúc không hợp lệ ({exc})")
            else:
                for p_idx, p_ent in enumerate(process_entry.entities):
                    if tables and p_ent.table not in tables:
                        errors.append(
                            f"process.entities[{p_idx}]: bảng '{p_ent.table}' chưa khai báo trong database.tables"
                        )
                    if not p_ent.states:
                        errors.append(
                            f"process.entities[{p_idx}]: 'states' không được rỗng"
                        )
                    state_set = set(p_ent.states)
                    if p_ent.initial_state and p_ent.initial_state not in state_set:
                        errors.append(
                            f"process.entities[{p_idx}]: initial_state '{p_ent.initial_state}' không nằm trong states"
                        )
                    for t_idx, tr in enumerate(p_ent.transitions):
                        if tr.to_state not in state_set:
                            errors.append(
                                f"process.entities[{p_idx}].transitions[{t_idx}]: to '{tr.to_state}' không nằm trong states"
                            )
                        if tr.from_state != "*" and tr.from_state not in state_set:
                            errors.append(
                                f"process.entities[{p_idx}].transitions[{t_idx}]: from '{tr.from_state}' không nằm trong states"
                            )
                        if tr.guard and tr.guard.no_open_children:
                            for c_idx, child_guard in enumerate(
                                tr.guard.no_open_children
                            ):
                                if tables and child_guard.table not in tables:
                                    errors.append(
                                        f"process.entities[{p_idx}].transitions[{t_idx}].guard.no_open_children[{c_idx}]: "
                                        f"bảng '{child_guard.table}' chưa khai báo trong database.tables"
                                    )
                                if not child_guard.foreign_key.strip():
                                    errors.append(
                                        f"process.entities[{p_idx}].transitions[{t_idx}].guard.no_open_children[{c_idx}]: "
                                        "'foreign_key' không được rỗng"
                                    )
                                if not child_guard.closed_states:
                                    errors.append(
                                        f"process.entities[{p_idx}].transitions[{t_idx}].guard.no_open_children[{c_idx}]: "
                                        "'closed_states' không được rỗng"
                                    )

        sla_entry: ManifestSLA | None = None
        if raw.get("sla") is not None:
            try:
                sla_entry = ManifestSLA.model_validate(raw["sla"])
            except Exception as exc:
                errors.append(f"sla: cấu trúc không hợp lệ ({exc})")
            else:
                for s_idx, rule in enumerate(sla_entry.rules):
                    if (
                        rule.response_hours is not None
                        and rule.response_hours > rule.resolve_hours
                    ):
                        errors.append(
                            f"sla.rules[{s_idx}]: response_hours ({rule.response_hours}) không được lớn hơn resolve_hours ({rule.resolve_hours})"
                        )

        # ─── Raise tất cả lỗi nếu có ───
        if errors:
            raise DSLInvalidParametersError(
                f"Manifest validation failed ({len(errors)} lỗi):\n"
                + "\n".join(f"  - {e}" for e in errors)
            )

        # ─── Build ManifestEntity ───
        try:
            entity = ManifestEntity(
                # Metadata
                name=name,
                display_name=raw["display_name"],
                version=raw["version"],
                description=raw["description"],
                author=raw["author"],
                license=raw["license"],
                icon_url=raw.get("icon_url"),
                is_official=raw.get("is_official", False),
                homepage_url=raw.get("homepage_url"),
                category=raw.get("category", "Utilities"),
                tags=raw.get("tags", []) or [],
                screenshots=raw.get("screenshots", []) or [],
                long_description=raw.get("long_description"),
                # Credentials Schema
                credentials_schema=[
                    CredentialFieldEntry(**c) for c in (creds_raw or [])
                ],
                # Database
                tables=tables,
                seed_file=database_section.get("seed_file"),
                default_config=database_section.get("default_config", {}) or {},
                # Workflows
                workflows=[WorkflowEntry(**wf) for wf in workflows_raw],
                # Dashboards
                dashboards=[
                    DashboardEntry(**db) for db in (raw.get("dashboards", []) or [])
                ],
                # UI Apps
                ui_apps=[UIAppEntry(**app) for app in ui_apps_raw],
                # Roles
                roles=[RoleEntry(**role) for role in (raw.get("roles", []) or [])],
                # Event Subscriptions
                event_subscriptions=[
                    EventSubscriptionEntry(**sub)
                    for sub in (raw.get("event_subscriptions", []) or [])
                ],
                # Event Publications
                event_publications=[
                    EventPublicationEntry(**pub)
                    for pub in (raw.get("event_publications", []) or [])
                ],
                # Dependencies
                dependencies_required=[
                    DependencySpec(**dep)
                    for dep in (
                        (raw.get("dependencies", {}) or {}).get("required", []) or []
                    )
                ],
                dependencies_optional=[
                    DependencySpec(**dep)
                    for dep in (
                        (raw.get("dependencies", {}) or {}).get("optional", []) or []
                    )
                ],
                # NGSI-LD
                ngsi=ngsi_entry,
                # Process & SLA
                process=process_entry,
                sla=sla_entry,
            )
        except Exception as exc:
            raise DSLInvalidParametersError(
                f"Manifest entity construction failed: {exc}"
            ) from exc

        logger.info(
            "Manifest validated successfully",
            extra={
                "plugin_name": entity.name,
                "version": entity.version,
                "tables_count": len(entity.tables),
                "workflows_count": len(entity.workflows),
                "dashboards_count": len(entity.dashboards),
                "ui_apps_count": len(entity.ui_apps),
                "roles_count": len(entity.roles),
            },
        )
        return entity
