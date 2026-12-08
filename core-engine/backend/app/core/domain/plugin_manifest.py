# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# Core Domain — Plugin Manifest Entities
# Single source of truth for plugin manifest structure.
# ManifestValidator (use_cases) validates data; this module defines the domain model.

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

# ─────────────────────────────────────────────────────────────
# CREDENTIAL SCHEMA (§3.0 — mới)
# ─────────────────────────────────────────────────────────────


class ManifestCredentialField(BaseModel):
    """
    Mô tả một trường credential mà plugin yêu cầu khi cài đặt.
    Frontend sẽ render form động dựa trên danh sách này.
    Không lưu vào DB của Proteus — chỉ forward sang n8n / Secrets Vault.
    """

    key: str
    """Khóa định danh (sẽ là key trong dict gửi sang n8n)."""

    label: str
    """Nhãn hiển thị trên UI (tiếng Việt hoặc tiếng Anh)."""

    type: Literal["string", "password", "number", "boolean", "select"] = "string"
    """Kiểu input: string | password | number | boolean | select."""

    required: bool = True
    """True nếu plugin không thể hoạt động nếu thiếu field này."""

    placeholder: str | None = None
    """Gợi ý giá trị mẫu hiển thị trong input."""

    description: str | None = None
    """Mô tả chi tiết về ý nghĩa của field."""

    default: str | int | bool | None = None
    """Giá trị mặc định (nếu có)."""

    options: list[str] | None = None
    """Danh sách lựa chọn — chỉ dùng khi type='select'."""

    credential_type_name: str | None = None
    """n8n credential type name (VD: 'smtp', 'githubApi', 'postgres').
    Nếu None → dùng giá trị của 'key' làm fallback."""


# ─────────────────────────────────────────────────────────────
# SUB-MODELS
# ─────────────────────────────────────────────────────────────


class ManifestCompatibility(BaseModel):
    proteus_os_min_version: str
    dsl_spec_version: str | None = None


class ManifestDatabase(BaseModel):
    tables: list[str] = Field(default_factory=list)
    seed_file: str | None = None
    default_config: dict[str, Any] = Field(default_factory=dict)


class ManifestWorkflow(BaseModel):
    # Định danh action ổn định để UI/backend gọi qua
    # POST /plugins/{code}/actions/{id} (VD: "wf_asset_request").
    # Optional để tương thích manifest cũ — khi thiếu, dispatcher
    # fallback sang stem của `file` (VD: workflows/foo.json → "foo").
    id: str | None = None
    file: str
    name: str
    description: str | None = None
    trigger: str  # webhook, cron, manual
    cron_expression: str | None = None


class ManifestDashboard(BaseModel):
    file: str
    name: str
    description: str | None = None


class ManifestUI(BaseModel):
    external_url: str | None = None


class ManifestRole(BaseModel):
    name: str
    display_name: str | None = None
    description: str | None = None
    permissions: list[str] = Field(default_factory=list)


class ManifestEventSubscription(BaseModel):
    source_plugin: str
    event_types: list[str] = Field(default_factory=list)
    handler_workflow: str


class ManifestEventPublication(BaseModel):
    event_type: str
    description: str | None = None
    payload_schema: dict[str, Any] = Field(default_factory=dict)


class ManifestDependency(BaseModel):
    plugin: str
    reason: str | None = None
    min_version: str | None = None


class ManifestDependencies(BaseModel):
    required: list[ManifestDependency] = Field(default_factory=list)
    optional: list[ManifestDependency] = Field(default_factory=list)


class ManifestChangelogEntry(BaseModel):
    """Một entry trong changelog của plugin."""

    version: str
    date: str | None = None
    changes: list[str] = Field(default_factory=list)


# ─────────────────────────────────────────────────────────────
# NGSI-LD SCHEMA (Lớp 3 — Issue #828)
# ─────────────────────────────────────────────────────────────


class ManifestNGSIAttribute(BaseModel):
    column: str
    target: str
    type: Literal["Property", "Relationship", "GeoProperty"] = "Property"


class ManifestNGSIRelationship(BaseModel):
    column: str
    target: str
    entity_type: str
    id_pattern: str | None = None


class ManifestNGSIGeoAttribute(BaseModel):
    column_lat: str | None = None
    column_lon: str | None = None
    column_geom: str | None = None
    target: str = "location"


class ManifestNGSIEntity(BaseModel):
    table: str
    type: str
    id_pattern: str | None = None
    attributes: list[ManifestNGSIAttribute] = Field(default_factory=list)
    relationships: list[ManifestNGSIRelationship] = Field(default_factory=list)
    geo_attribute: ManifestNGSIGeoAttribute | None = None


class ManifestNGSI(BaseModel):
    entities: list[ManifestNGSIEntity] = Field(default_factory=list)


# ─────────────────────────────────────────────────────────────
# PROCESS (STATE MACHINE & POKA-YOKE GUARDS) + SLA (#901, #902)
# ─────────────────────────────────────────────────────────────


class ManifestChildGuard(BaseModel):
    """Rào chắn Poka-Yoke liên bảng: cấm chuyển trạng thái nếu còn bản ghi con chưa đóng."""

    table: str
    foreign_key: str
    status_field: str = "status"
    closed_states: list[str] = Field(default_factory=list)


class ManifestTransitionGuard(BaseModel):
    """Rào chắn Poka-Yoke kiểm tra điều kiện bắt buộc khi chuyển trạng thái."""

    required_fields: list[str] = Field(default_factory=list)
    non_empty_fields: list[str] = Field(default_factory=list)
    allowed_roles: list[str] = Field(default_factory=list)
    no_open_children: list[ManifestChildGuard] = Field(default_factory=list)
    error_message: str | None = None


class ManifestProcessTransition(BaseModel):
    """Chuyển đổi trạng thái hợp lệ giữa 2 trạng thái của thực thể plugin."""

    model_config = ConfigDict(populate_by_name=True)

    from_state: str = Field(alias="from")
    to_state: str = Field(alias="to")
    action: str | None = None
    required_fields: list[str] = Field(default_factory=list)
    guard: ManifestTransitionGuard | None = None


class ManifestProcessEntity(BaseModel):
    """Định nghĩa State Machine + Poka-Yoke cho 1 bảng nghiệp vụ."""

    table: str
    status_field: str = "status"
    states: list[str] = Field(default_factory=list)
    initial_state: str | None = None
    transitions: list[ManifestProcessTransition] = Field(default_factory=list)


class ManifestProcess(BaseModel):
    """Khối `process` tùy chọn trong manifest.yaml (hỗ trợ cả shorthand đơn bảng)."""

    entities: list[ManifestProcessEntity] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def _normalize_single_entity_shorthand(cls, values: Any) -> Any:
        if isinstance(values, dict) and "entities" not in values and "table" in values:
            return {"entities": [values]}
        return values


class ManifestSLARule(BaseModel):
    """Quy tắc cam kết SLA theo mức ưu tiên / bảng dữ liệu."""

    table: str | None = None
    priority: str | None = None
    response_hours: float | None = Field(default=None, gt=0)
    resolve_hours: float = Field(..., gt=0)
    escalate_to_role: str | None = None
    warning_threshold_pct: int = Field(default=80, ge=1, le=100)


class ManifestSLA(BaseModel):
    """Khối `sla` tùy chọn trong manifest.yaml."""

    business_hours_only: bool = False
    rules: list[ManifestSLARule] = Field(default_factory=list)


# ─────────────────────────────────────────────────────────────
# ROOT ENTITY
# ─────────────────────────────────────────────────────────────

# Danh mục plugin hợp lệ
VALID_PLUGIN_CATEGORIES = frozenset(
    {
        "HR",
        "CRM",
        "Finance",
        "Analytics",
        "Communication",
        "Utilities",
        "IT",
        "Operations",
        "Legal",
        "Other",
    }
)


class PluginManifest(BaseModel):
    """
    Domain Entity representing the parsed manifest.yaml of a Plugin.
    Đây là single source of truth cho cấu trúc manifest.
    ManifestValidator (use_cases) validate dữ liệu trước khi tạo entity này.
    """

    # ─── Metadata bắt buộc (§3.1) ─────────────────────────────
    name: str
    display_name: str
    version: str
    description: str
    author: str
    license: str

    # ─── Metadata tùy chọn ────────────────────────────────────
    icon_url: str | None = None
    is_official: bool = False
    synthesized: bool = False
    reviewed: bool = False
    homepage_url: str | None = None
    category: str = "Utilities"
    """Danh mục plugin: HR | CRM | Finance | Analytics | Communication |
    Utilities | IT | Operations | Legal | Other"""
    tags: list[str] = Field(default_factory=list)
    """Tags tìm kiếm (VD: ['nhân sự', 'chấm công'])."""
    screenshots: list[str] = Field(default_factory=list)
    """Đường dẫn đến ảnh chụp màn hình trong thư mục plugin."""
    long_description: str | None = None
    """Mô tả chi tiết dạng Markdown, hiển thị trên Plugin Detail page."""

    # ─── Credentials (§3.0 — mới) ─────────────────────────────
    credentials_schema: list[ManifestCredentialField] = Field(default_factory=list)
    """
    Khai báo các credentials cần thiết khi cài đặt plugin.
    Frontend render form động dựa trên danh sách này.
    Plugin không cần credentials bên ngoài → để danh sách rỗng [].
    """

    # ─── Compatibility ─────────────────────────────────────────
    compatibility: ManifestCompatibility

    # ─── Database ─────────────────────────────────────────────
    database: ManifestDatabase | None = None

    # ─── Extensions ───────────────────────────────────────────
    workflows: list[ManifestWorkflow] = Field(default_factory=list)
    dashboards: list[ManifestDashboard] = Field(default_factory=list)
    ui: ManifestUI | None = None
    roles: list[ManifestRole] = Field(default_factory=list)
    event_subscriptions: list[ManifestEventSubscription] = Field(default_factory=list)
    event_publications: list[ManifestEventPublication] = Field(default_factory=list)
    dependencies: ManifestDependencies = Field(default_factory=ManifestDependencies)

    # ─── Changelog ────────────────────────────────────────────
    changelog: list[ManifestChangelogEntry] = Field(default_factory=list)

    # ─── Migrations ───────────────────────────────────────────
    migrations: list[str] = Field(default_factory=list)

    # ─── NGSI-LD (Lớp 3 — Context Broker & Digital Twin) ──────
    ngsi: ManifestNGSI | None = None

    # ─── Process & SLA (5 RÕ / Poka-Yoke — #901) ───────────────
    process: ManifestProcess | None = None
    sla: ManifestSLA | None = None

    @model_validator(mode="before")
    @classmethod
    def _normalize_legacy_events_block(cls, values: Any) -> Any:
        """Hỗ trợ khối `events: { consumes, produces }` trong YAML (#865.4)."""
        if not isinstance(values, dict):
            return values
        events_cfg = values.get("events")
        if not isinstance(events_cfg, dict):
            return values

        data = dict(values)
        consumes = events_cfg.get("consumes") or []
        produces = events_cfg.get("produces") or []

        if consumes and not data.get("event_subscriptions"):
            # Xác định handler_workflow mặc định từ workflows webhook (nếu có)
            default_handler = ""
            raw_workflows = data.get("workflows") or []
            if isinstance(raw_workflows, list):
                for wf in raw_workflows:
                    wf_dict = (
                        wf
                        if isinstance(wf, dict)
                        else (wf.model_dump() if hasattr(wf, "model_dump") else {})
                    )
                    if wf_dict.get("trigger") == "webhook" and wf_dict.get("file"):
                        default_handler = str(wf_dict["file"])
                        break
            if not default_handler:
                plugin_prefix = str(data.get("name") or "plugin").split("-")[0]
                default_handler = f"{plugin_prefix}.events.handle"

            grouped_by_source: dict[str, list[str]] = {}
            subs: list[dict[str, Any]] = []
            for item in consumes:
                if isinstance(item, dict):
                    src = item.get("source_plugin")
                    ev_types = item.get("event_types")
                    if not ev_types and item.get("event_type"):
                        ev_types = [str(item["event_type"])]
                    if not src and ev_types:
                        prefix = str(ev_types[0]).split(".", 1)[0]
                        src = (
                            "it-helpdesk-module"
                            if prefix == "it"
                            else (
                                prefix
                                if prefix.endswith("-module")
                                else f"{prefix}-module"
                            )
                        )
                    subs.append(
                        {
                            "source_plugin": src or "core",
                            "event_types": list(ev_types or []),
                            "handler_workflow": item.get("handler_workflow")
                            or default_handler,
                        }
                    )
                elif isinstance(item, str) and item.strip():
                    ev = item.strip()
                    if "." in ev:
                        prefix = ev.split(".", 1)[0]
                        src = (
                            "it-helpdesk-module"
                            if prefix == "it"
                            else (
                                prefix
                                if prefix.endswith("-module")
                                else f"{prefix}-module"
                            )
                        )
                    else:
                        src = "core"
                    grouped_by_source.setdefault(src, []).append(ev)

            for src, ev_list in grouped_by_source.items():
                subs.append(
                    {
                        "source_plugin": src,
                        "event_types": ev_list,
                        "handler_workflow": default_handler,
                    }
                )
            data["event_subscriptions"] = subs

        if produces and not data.get("event_publications"):
            pubs: list[dict[str, Any]] = []
            for item in produces:
                if isinstance(item, dict):
                    ev_type = item.get("event_type") or item.get("type")
                    if ev_type:
                        pubs.append(
                            {
                                "event_type": str(ev_type),
                                "description": item.get("description"),
                                "payload_schema": item.get("payload_schema") or {},
                            }
                        )
                elif isinstance(item, str) and item.strip():
                    pubs.append({"event_type": item.strip()})
            data["event_publications"] = pubs

        return data

    def get_credentials_schema_as_dict(self) -> list[dict[str, Any]]:
        """Trả về credentials_schema dưới dạng list[dict] để lưu vào DB (JSONB)."""
        return [f.model_dump(exclude_none=True) for f in self.credentials_schema]

    def requires_credentials(self) -> bool:
        """Kiểm tra xem plugin có yêu cầu credentials bắt buộc không."""
        return any(f.required for f in self.credentials_schema)
