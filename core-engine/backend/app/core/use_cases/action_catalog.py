# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# Core Domain — Dynamic DX-DSL Action Catalog.
# Dựng danh sách actions AI được phép gọi từ:
#   1. Core actions tĩnh (docs/dsl-spec.md §3.1), và
#   2. Workflows trigger=webhook của các plugin tenant đã cài (ACTIVE).
# Effect là heuristic theo tên action (list/get/read/search/summary/report → read,
# còn lại → write) vì manifest v1 chưa khai báo effect — hiển thị rõ cho LLM
# là "gợi ý", quyết định cuối thuộc về DSLValidator + Human-in-the-loop.

from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.infrastructure.config import settings

logger = logging.getLogger(__name__)

_ACTION_SEGMENT_PATTERN = re.compile(r"^[a-z0-9_-]+$")
_PLUGIN_CODE_PATTERN = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
_KNOWN_PLUGIN_PREFIXES: dict[str, str] = {
    "it": "it-helpdesk-module",
}
VIRTUAL_RECORD_UPDATE_ACTION = "wf_record_update"
VIRTUAL_RECORD_READ_ACTION = "wf_record_read"
VIRTUAL_PLUGIN_WORKFLOW_IDS: frozenset[str] = frozenset(
    {VIRTUAL_RECORD_UPDATE_ACTION, VIRTUAL_RECORD_READ_ACTION}
)
_SERVER_OWNED_HINT_COLS: frozenset[str] = frozenset(
    {
        "id",
        "tenant_id",
        "created_at",
        "updated_at",
        "deleted_at",
        "created_by",
        "updated_by",
    }
)


def _detect_plugins_dir() -> Path:
    """Tìm thư mục plugins theo PLUGINS_DIR, fallback an toàn cho mọi layout."""
    configured = Path(settings.PLUGINS_DIR)
    if configured.is_dir():
        return configured.resolve()
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "plugins"
        if candidate.is_dir():
            return candidate.resolve()
    return configured


_DEFAULT_PLUGINS_DIR = _detect_plugins_dir()


def _resolve_plugin_base(manifest_parser: Any, plugin_code: str) -> Path | None:
    """Tìm thư mục gốc của plugin (hỗ trợ cả PLUGINS_DIR & RUNTIME_PLUGINS_DIR)."""
    if manifest_parser is not None:
        resolver = getattr(manifest_parser, "resolve_plugin_dir", None)
        if callable(resolver):
            resolved = resolver(plugin_code)
            if isinstance(resolved, Path) and resolved.is_dir():
                return resolved.resolve()
        raw_pdir = getattr(manifest_parser, "plugins_dir", None) or getattr(
            manifest_parser, "_plugins_dir", None
        )
        if isinstance(raw_pdir, str | Path):
            candidate = Path(raw_pdir) / plugin_code
            if candidate.is_dir():
                return candidate.resolve()
        raw_rdir = getattr(manifest_parser, "runtime_plugins_dir", None)
        if isinstance(raw_rdir, str | Path):
            candidate = Path(raw_rdir) / plugin_code
            if candidate.is_dir():
                return candidate.resolve()
    return None


def _ensure_inside_plugins_dir(plugins_dir: Path, target: Path) -> Path:
    """Resolve + chặn path traversal (../) — raise ValueError nếu vượt ngoài."""
    base = plugins_dir.resolve()
    resolved = (
        (base / target).resolve() if not target.is_absolute() else target.resolve()
    )
    try:
        _inside = resolved.is_relative_to(base)
    except AttributeError:  # Python < 3.9
        _inside = base in resolved.parents or resolved == base
    if not _inside:
        raise ValueError(f"Path vượt ngoài plugins_dir: {target}")
    return resolved


READ_HINTS = (
    "list",
    "get",
    "read",
    "search",
    "summary",
    "report",
    "balance",
    "check",
    "overview",
    "metrics",
)


@dataclass
class CatalogAction:
    action: str
    effect_hint: str
    description: str


CORE_ACTIONS: list[CatalogAction] = [
    CatalogAction(
        "core.chat.reply",
        "read",
        "Trả lời chào hỏi / câu chuyện ngoài nghiệp vụ. Không chạm dữ liệu.",
    ),
    CatalogAction("core.plugins.list", "read", "Liệt kê plugin đã cài của tổ chức."),
    CatalogAction(
        "core.plugins.install", "write", "Cài plugin mới (cần tenant_admin)."
    ),
    CatalogAction("core.users.list", "read", "Liệt kê người dùng trong tenant."),
    CatalogAction(
        "core.users.deactivate", "critical", "Vô hiệu hóa tài khoản (2 duyệt)."
    ),
    CatalogAction(
        "core.knowledge.search", "read", "Tìm kiếm tri thức nội bộ (RAG, có trích dẫn)."
    ),
    CatalogAction("core.knowledge.ingest", "write", "Nạp tài liệu mới vào RAG."),
    CatalogAction(
        "core.knowledge.save",
        "write",
        "Lưu/tạo tài liệu mới vào tri thức nội bộ (Outline Wiki). Cần phê duyệt.",
    ),
    CatalogAction(
        "core.context.query",
        "read",
        "Tra cứu trạng thái thời gian thực của Bản sao số (Digital Twin: phòng họp, tài sản, nhân sự, sự cố, cảnh báo).",
    ),
]

# Core read actions mở cho MỌI role đã đăng nhập (docs/dsl-spec.md §3.1,
# clarification §9 RAG Assistant): chỉ đọc dữ liệu tenant mình, không duyệt.
CORE_PUBLIC_READ_ACTIONS: frozenset[str] = frozenset(
    {
        "core.chat.reply",
        "core.plugins.list",
        "core.knowledge.search",
        "core.context.query",
    }
)


def derive_action_effect(action: str) -> str:
    """Server-side derive effect (read | write | critical) từ catalog (#684)."""
    for ca in CORE_ACTIONS:
        if ca.action == action:
            return ca.effect_hint

    critical_keywords = (
        "delete",
        "purge",
        "destroy",
        "drop",
        "deactivate",
        "revoke",
        "reset_password",
    )
    action_lower = action.lower()
    if any(k in action_lower for k in critical_keywords):
        return "critical"

    parts = action.split(".")
    if len(parts) >= 3:
        verb = parts[-1].lower()
        if any(h in verb for h in READ_HINTS):
            return "read"
        return "write"

    if any(h in action_lower for h in READ_HINTS):
        return "read"
    return "write"


def infer_effect(action_id: str) -> str:
    lowered = action_id.lower()
    if any(h in lowered for h in READ_HINTS):
        return "read"
    return "write"


FALLBACK_PROMPT_ACTIONS = (
    '1. "hr.leave_requests.batch_approve": (effect: write) Duyệt nghỉ phép, '
    "phê duyệt đơn.\n"
    '2. "core.users.delete": (effect: critical) Xóa người dùng, xoá nhân viên.\n'
    '3. "hr.employees.read": (effect: read) Tìm kiếm thông tin nhân viên, '
    "đọc thông tin."
)


def _append_manifest_actions(
    actions: list[CatalogAction],
    manifest_parser: Any,
    manifest: Any,
    prefix: str,
) -> None:
    """Nạp các webhook workflows và virtual read/update actions của một plugin."""
    emitted_update = False
    emitted_read = False
    for wf in manifest.workflows or []:
        if getattr(wf, "trigger", None) != "webhook":
            continue
        action_id = getattr(wf, "id", None) or Path(wf.file).stem
        if action_id == VIRTUAL_RECORD_UPDATE_ACTION:
            emitted_update = True
        if action_id == VIRTUAL_RECORD_READ_ACTION:
            emitted_read = True
        actions.append(
            CatalogAction(
                action=f"{prefix}.{action_id}",
                effect_hint=infer_effect(action_id),
                description=getattr(wf, "description", "")
                or getattr(wf, "name", action_id),
            )
        )
    if not emitted_read and _should_expose_record_read(manifest_parser, manifest):
        actions.append(
            CatalogAction(
                action=f"{prefix}.{VIRTUAL_RECORD_READ_ACTION}",
                effect_hint="read",
                description=_build_plugin_read_description(manifest_parser, manifest),
            )
        )
    if not emitted_update and _should_expose_record_update(manifest_parser, manifest):
        actions.append(
            CatalogAction(
                action=f"{prefix}.{VIRTUAL_RECORD_UPDATE_ACTION}",
                effect_hint="write",
                description=_build_plugin_update_description(manifest_parser, manifest),
            )
        )


def build_catalog(
    plugin_repo=None,
    manifest_parser=None,
    tenant_id=None,
    include_static: bool = True,
) -> list[CatalogAction]:
    """Dựng catalog đồng bộ từ manifests (dùng cho prompt/UI).

    Phiên bản async ở dưới dùng khi cần lọc theo plugin ACTIVE của tenant.
    """
    actions: list[CatalogAction] = list(CORE_ACTIONS) if include_static else []
    if manifest_parser is None:
        return actions
    try:
        manifest_entries: list[Path] = []
        iter_fn = getattr(manifest_parser, "iter_plugin_dirs", None)
        if callable(iter_fn):
            raw_entries = iter_fn()
            if isinstance(raw_entries, list):
                manifest_entries = [
                    p for p, _is_rt in raw_entries if isinstance(p, Path)
                ]
        if not manifest_entries:
            plugins_dir: Path | None = getattr(manifest_parser, "plugins_dir", None)
            if plugins_dir is None:
                plugins_dir = getattr(manifest_parser, "_plugins_dir", None)
            if plugins_dir is None:
                return actions
            manifest_entries = [
                mp.parent for mp in sorted(Path(plugins_dir).glob("*/manifest.yaml"))
            ]
        for plugin_dir in manifest_entries:
            try:
                manifest = manifest_parser.parse(plugin_dir.name)
            except Exception as e:
                logger.warning("Bỏ qua manifest lỗi %s: %s", plugin_dir, e)
                continue
            prefix = manifest.name.split("-")[0]
            _append_manifest_actions(actions, manifest_parser, manifest, prefix)
    except Exception as e:
        logger.warning("Không dựng được catalog động: %s", e)
    return actions


_CATALOG_CACHE_TTL_S = 60.0
_CATALOG_CACHE_MAX_ENTRIES = 256
_CATALOG_CACHE: dict[tuple[Any, ...], tuple[float, tuple[CatalogAction, ...]]] = {}


def clear_catalog_cache() -> None:
    """Xóa cache catalog theo tenant (hữu ích khi test hoặc khi manifest đổi)."""
    _CATALOG_CACHE.clear()


def _parser_cache_key(manifest_parser: Any) -> tuple[Any, ...]:
    cls = type(manifest_parser)
    qual = f"{cls.__module__}.{cls.__qualname__}"
    pdir = getattr(manifest_parser, "plugins_dir", None) or getattr(
        manifest_parser, "_plugins_dir", None
    )
    rdir = getattr(manifest_parser, "runtime_plugins_dir", None)
    if cls.__name__ == "LocalManifestParser":
        return (qual, str(pdir or ""), str(rdir or ""))
    return (qual, id(manifest_parser), str(pdir or ""), str(rdir or ""))


def _active_plugins_hash(plugins: list[Any]) -> str:
    rows: list[tuple[str, str, str, str]] = []
    for plugin in plugins or []:
        code = str(getattr(plugin, "code_name", "") or "")
        if not code:
            continue
        version = str(getattr(plugin, "version", "") or "")
        status = str(getattr(plugin, "status", "") or "")
        updated = str(getattr(plugin, "updated_at", "") or "")
        rows.append((code, version, status, updated))
    rows.sort()
    payload = json.dumps(rows, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


async def build_catalog_for_tenant(
    plugin_repo,
    manifest_parser,
    tenant_id,
    include_static: bool = True,
) -> list[CatalogAction]:
    """Catalog chỉ gồm plugin ACTIVE của tenant (+ core tĩnh), có cache TTL."""
    actions: list[CatalogAction] = list(CORE_ACTIONS) if include_static else []
    if plugin_repo is None or manifest_parser is None or tenant_id is None:
        return actions
    try:
        plugins, _ = await plugin_repo.list_installed(tenant_id=tenant_id)
    except Exception as e:
        logger.warning("Không liệt kê được plugin đã cài: %s", e)
        return actions

    plugins_hash = _active_plugins_hash(plugins)
    cache_key = (
        str(tenant_id),
        plugins_hash,
        bool(include_static),
        _parser_cache_key(manifest_parser),
    )
    now = time.monotonic()
    cached = _CATALOG_CACHE.get(cache_key)
    if cached is not None:
        expires_at, cached_actions = cached
        if now < expires_at:
            return list(cached_actions)
        _CATALOG_CACHE.pop(cache_key, None)

    parsed_manifests: list[Any] = []
    first_seg_counts: dict[str, int] = {}
    for plugin in plugins:
        code = getattr(plugin, "code_name", None)
        if not code:
            continue
        try:
            manifest = manifest_parser.parse(code)
            parsed_manifests.append(manifest)
            seg = manifest.name.split("-")[0]
            first_seg_counts[seg] = first_seg_counts.get(seg, 0) + 1
        except Exception as e:
            logger.warning("Bỏ qua manifest lỗi %s: %s", code, e)
            continue

    for manifest in parsed_manifests:
        seg = manifest.name.split("-")[0]
        prefix = (
            manifest.name.removesuffix("-module")
            if first_seg_counts.get(seg, 0) > 1
            else seg
        )
        _append_manifest_actions(actions, manifest_parser, manifest, prefix)

    if len(_CATALOG_CACHE) >= _CATALOG_CACHE_MAX_ENTRIES:
        oldest_key = next(iter(_CATALOG_CACHE), None)
        if oldest_key is not None:
            _CATALOG_CACHE.pop(oldest_key, None)
    _CATALOG_CACHE[cache_key] = (now + _CATALOG_CACHE_TTL_S, tuple(actions))
    return list(actions)


def _load_plugin_ui_schema(
    manifest_parser: Any, plugin_code: str
) -> dict[str, Any] | None:
    """Đọc `ui_schema.json` của plugin (nếu có) để sinh mô tả cột cho AI Catalog."""
    plugin_dir = _resolve_plugin_base(manifest_parser, plugin_code)
    if plugin_dir is None:
        return None
    ui_path = plugin_dir / "ui_schema.json"
    if not ui_path.is_file():
        return None
    try:
        parsed = json.loads(ui_path.read_text(encoding="utf-8-sig"))
        return parsed if isinstance(parsed, dict) else None
    except (OSError, json.JSONDecodeError):
        return None


def _build_plugin_update_description(manifest_parser: Any, manifest: Any) -> str:
    """Sinh mô tả chi tiết bảng & cột cho action ảo `<prefix>.wf_record_update`."""
    display = str(
        getattr(manifest, "display_name", None)
        or getattr(manifest, "name", None)
        or "phân hệ"
    ).strip()
    ui_schema = _load_plugin_ui_schema(
        manifest_parser, str(getattr(manifest, "name", ""))
    )
    if ui_schema and isinstance(ui_schema.get("tabs"), list) and ui_schema["tabs"]:
        tab_hints: list[str] = []
        for tab in ui_schema["tabs"][:4]:
            if not isinstance(tab, dict):
                continue
            label = str(tab.get("label") or tab.get("table") or "").strip()
            table = str(tab.get("table") or "").strip()
            cols = [
                f"{c.get('key')}={c.get('label') or c.get('key')}"
                for c in (tab.get("columns") or [])
                if isinstance(c, dict)
                and c.get("key")
                and str(c.get("key")) not in _SERVER_OWNED_HINT_COLS
            ]
            col_summary = ", ".join(cols[:8])
            if table and col_summary:
                tab_hints.append(f"{label} [table={table}: {col_summary}]")
            elif table:
                tab_hints.append(f"{label} [table={table}]")
        if tab_hints:
            return (
                f"Cập nhật/sửa bản ghi hiện có trong {display} "
                f"(bảng/trường: {'; '.join(tab_hints)}). "
                "Dùng cho mọi yêu cầu sửa/cập nhật/đổi giá trị."
            )

    tables = [
        str(t)
        for t in (getattr(getattr(manifest, "database", None), "tables", None) or [])
        if t
    ]
    tables_str = ", ".join(tables[:6]) if tables else "dữ liệu phân hệ"
    return (
        f"Cập nhật/sửa bản ghi hiện có trong {display} "
        f"(bảng: {tables_str}). Dùng cho mọi yêu cầu sửa/cập nhật/đổi giá trị."
    )


def _should_expose_record_update(manifest_parser: Any, manifest: Any) -> bool:
    """Chỉ expose `<prefix>.wf_record_update` khi plugin có bảng DB hoặc ui_schema."""
    tables = getattr(getattr(manifest, "database", None), "tables", None) or []
    if tables:
        return True
    name = getattr(manifest, "name", None)
    if name:
        return _load_plugin_ui_schema(manifest_parser, str(name)) is not None
    return False


def _is_catalog_secret_table(table_name: str) -> bool:
    lower = str(table_name or "").strip().lower()
    return any(
        pat in lower
        for pat in (
            "payroll",
            "salary",
            "secret",
            "credential",
            "password",
            "token",
            "api_key",
            "private_key",
            "bank_account",
            "totp",
        )
    )


def _is_catalog_sensitive_col(col_name: str) -> bool:
    from app.core.use_cases.manifest_validator import PROHIBITED_NGSI_COLUMNS

    lower = str(col_name or "").strip().lower()
    if lower in PROHIBITED_NGSI_COLUMNS:
        return True
    return any(
        pat in lower
        for pat in (
            "password",
            "passwd",
            "secret",
            "token",
            "api_key",
            "private_key",
            "hash",
            "credential",
        )
    )


def _manifest_non_secret_tables(manifest_parser: Any, manifest: Any) -> list[str]:
    ordered: list[str] = []
    seen: set[str] = set()
    for t in getattr(getattr(manifest, "database", None), "tables", None) or []:
        tstr = str(t or "").strip()
        if tstr and tstr not in seen and not _is_catalog_secret_table(tstr):
            seen.add(tstr)
            ordered.append(tstr)
    ui_schema = _load_plugin_ui_schema(
        manifest_parser, str(getattr(manifest, "name", "") or "")
    )
    if ui_schema and isinstance(ui_schema.get("tabs"), list):
        for tab in ui_schema["tabs"]:
            if isinstance(tab, dict):
                tstr = str(tab.get("table") or "").strip()
                if tstr and tstr not in seen and not _is_catalog_secret_table(tstr):
                    seen.add(tstr)
                    ordered.append(tstr)
    return ordered


def _should_expose_record_read(manifest_parser: Any, manifest: Any) -> bool:
    """Expose `<prefix>.wf_record_read` khi plugin có bảng chưa được workflow *_read bao phủ."""
    tables = _manifest_non_secret_tables(manifest_parser, manifest)
    if not tables:
        return False
    read_wf_ids = [
        (getattr(wf, "id", None) or Path(wf.file).stem).lower()
        for wf in (getattr(manifest, "workflows", None) or [])
        if getattr(wf, "trigger", None) == "webhook"
        and infer_effect(str(getattr(wf, "id", None) or Path(wf.file).stem)) == "read"
    ]
    if not read_wf_ids:
        return True
    uncovered = [
        t
        for t in tables
        if not any(
            t.lower() in wid or t.split("_", 1)[-1].lower() in wid
            for wid in read_wf_ids
        )
    ]
    return bool(uncovered)


def _build_plugin_read_description(manifest_parser: Any, manifest: Any) -> str:
    """Mô tả danh sách bảng & cột an toàn (đã loại cột NĐ 13/2023) cho `<prefix>.wf_record_read`."""
    display = str(
        getattr(manifest, "display_name", None)
        or getattr(manifest, "name", None)
        or "phân hệ"
    ).strip()
    ui_schema = _load_plugin_ui_schema(
        manifest_parser, str(getattr(manifest, "name", "") or "")
    )
    if ui_schema and isinstance(ui_schema.get("tabs"), list) and ui_schema["tabs"]:
        hints: list[str] = []
        for tab in ui_schema["tabs"][:5]:
            if not isinstance(tab, dict):
                continue
            table = str(tab.get("table") or "").strip()
            if not table or _is_catalog_secret_table(table):
                continue
            label = str(tab.get("label") or table).strip()
            cols = [
                f"{c.get('key')}={c.get('label') or c.get('key')}"
                for c in (tab.get("columns") or [])
                if isinstance(c, dict)
                and c.get("key")
                and str(c.get("key")) not in _SERVER_OWNED_HINT_COLS
                and not _is_catalog_sensitive_col(str(c.get("key")))
            ]
            col_summary = ", ".join(cols[:8])
            if col_summary:
                hints.append(f"{label} [table={table}: {col_summary}]")
            else:
                hints.append(f"{label} [table={table}]")
        if hints:
            return (
                f"Đọc, tra cứu, lọc ngữ nghĩa hoặc thống kê bản ghi trong {display} "
                f"(chọn `table`: {'; '.join(hints)})."
            )

    tables = _manifest_non_secret_tables(manifest_parser, manifest)
    tables_str = ", ".join(tables[:8]) if tables else "dữ liệu phân hệ"
    return (
        f"Đọc, tra cứu, lọc ngữ nghĩa hoặc thống kê bản ghi trong {display} "
        f"(chọn `table` trong: {tables_str})."
    )


def render_for_prompt(actions: list[CatalogAction], limit: int = 80) -> str:
    if len(actions) <= limit:
        return "\n".join(
            f'- "{a.action}" (effect gợi ý: {a.effect_hint}) {a.description}'
            for a in actions
        )

    # Ưu tiên giữ core actions và toàn bộ actions `read` (bao gồm `wf_record_read`) trong quota 60
    prioritized: list[CatalogAction] = []
    seen_actions: set[str] = set()
    for bucket in (
        [a for a in actions if a.action.startswith("core.")],
        [a for a in actions if a.effect_hint == "read"],
        actions,
    ):
        for act in bucket:
            if act.action in seen_actions:
                continue
            seen_actions.add(act.action)
            prioritized.append(act)
            if len(prioritized) >= limit:
                break
        if len(prioritized) >= limit:
            break

    lines = [
        f'- "{a.action}" (effect gợi ý: {a.effect_hint}) {a.description}'
        for a in prioritized
    ]
    lines.append(f"... và {len(actions) - len(prioritized)} actions khác.")
    return "\n".join(lines)


def resolve_workflow_webhook_url(
    manifest_parser, plugin_code: str, action_id: str, tenant_id: Any = None
) -> str:
    """Dựng n8n webhook URL cho action 2-part {prefix}.{workflow_id}.

    Đọc workflow JSON của plugin, lấy webhook node path (giống
    PluginActionUseCase._resolve_webhook_url để 2 đường gọi nhất quán).
    Validate regex từng segment + chặn ../ + resolve().is_relative_to().
    """
    from app.infrastructure.config import settings

    if not isinstance(plugin_code, str) or not _PLUGIN_CODE_PATTERN.match(plugin_code):
        raise ValueError(f"Plugin '{plugin_code}' không hợp lệ.")
    if (
        not isinstance(action_id, str)
        or ".." in action_id
        or "/" in action_id
        or "\\" in action_id
        or not _ACTION_SEGMENT_PATTERN.match(action_id)
    ):
        raise ValueError(f"Action '{action_id}' không hợp lệ.")
    manifest = manifest_parser.parse(plugin_code)
    wf_file: str | None = None
    wf_webhook_path: str | None = None
    for wf in manifest.workflows or []:
        effective_id = getattr(wf, "id", None) or Path(wf.file).stem
        if effective_id == action_id and getattr(wf, "trigger", None) == "webhook":
            wf_file = wf.file
            wf_webhook_path = getattr(wf, "webhook_path", None)
            break
    if wf_file is None:
        raise ValueError(
            f"Action '{action_id}' không thuộc plugin '{plugin_code}' "
            f"hoặc không phải webhook trigger."
        )
    if ".." in wf_file or wf_file.startswith("/"):
        raise ValueError(f"File workflow '{wf_file}' không hợp lệ.")
    plugin_dir = _resolve_plugin_base(manifest_parser, plugin_code)
    if plugin_dir is not None:
        wf_path = _ensure_inside_plugins_dir(plugin_dir, Path(wf_file))
    else:
        plugins_dir = manifest_parser.plugins_dir
        wf_path = _ensure_inside_plugins_dir(
            Path(plugins_dir), Path(plugin_code) / wf_file
        )
    if not wf_path.is_file():
        raise ValueError(f"File workflow '{wf_file}' không tồn tại.")
    try:
        with open(wf_path, encoding="utf-8-sig") as f:
            wf_json = json.load(f)
    except (json.JSONDecodeError, OSError) as exc:
        raise ValueError(f"File workflow '{wf_file}' không đọc được: {exc}") from exc
    path = None
    for node in wf_json.get("nodes", []):
        if node.get("type") == "n8n-nodes-base.webhook":
            path = (node.get("parameters", {}) or {}).get("path")
            if path:
                break
    if not path and wf_webhook_path:
        path = wf_webhook_path
    if not path:
        raise ValueError(
            f"Workflow '{wf_file}' không có webhook node — "
            f"chỉ workflow webhook mới gọi được."
        )
    if tenant_id:
        tenant_short = str(tenant_id).replace("-", "")[:8]
        clean_path = str(path).lstrip("/")
        if not clean_path.startswith(f"t_{tenant_short}_"):
            path = f"t_{tenant_short}_{clean_path}"
    base = settings.N8N_URL.rstrip("/")
    return f"{base}/webhook/{str(path).lstrip('/')}"


def _read_manifest_name(manifest_file: Path) -> str | None:
    """Đọc nhanh trường top-level `name:` từ manifest.yaml."""
    try:
        for line in manifest_file.read_text(encoding="utf-8-sig").splitlines():
            stripped = line.strip()
            if stripped.startswith("name:"):
                raw_name = stripped.split(":", 1)[1].strip().strip('"').strip("'")
                if raw_name and _PLUGIN_CODE_PATTERN.match(raw_name):
                    return raw_name
    except OSError:
        return None
    return None


def resolve_plugin_code(
    prefix: str,
    *,
    plugins_dir: Path | str | None = None,
    manifest_parser: Any = None,
) -> str:
    """Ánh xạ prefix sang tên plugin thật trong `plugins/` (#884).

    Hỗ trợ cả `{prefix}-module` chuẩn (VD: `hr` -> `hr-module`) lẫn plugin nhiều từ
    như `it` -> `it-helpdesk-module` hoặc `lab` -> `lab-asset-module`.
    """
    clean = str(prefix or "").strip()
    if not clean or not _ACTION_SEGMENT_PATTERN.match(clean):
        return f"{clean}-module"
    if clean.endswith("-module") and _PLUGIN_CODE_PATTERN.match(clean):
        return clean

    candidate_dirs: list[Path] = []
    if plugins_dir is not None and isinstance(plugins_dir, str | Path):
        p = Path(plugins_dir)
        if p.is_dir():
            candidate_dirs.append(p)
    if manifest_parser is not None:
        for attr in ("plugins_dir", "_plugins_dir", "runtime_plugins_dir"):
            raw_pdir = getattr(manifest_parser, attr, None)
            if callable(raw_pdir):
                try:
                    raw_pdir = raw_pdir()
                except Exception:
                    raw_pdir = None
            if isinstance(raw_pdir, str | Path):
                p = Path(raw_pdir)
                if p.is_dir() and p not in candidate_dirs:
                    candidate_dirs.append(p)
    if _DEFAULT_PLUGINS_DIR.is_dir() and _DEFAULT_PLUGINS_DIR not in candidate_dirs:
        candidate_dirs.append(_DEFAULT_PLUGINS_DIR)
    try:
        from app.adapters.external.local_manifest_parser import LocalManifestParser

        rt_dir = LocalManifestParser().runtime_plugins_dir
        if (
            isinstance(rt_dir, Path)
            and rt_dir.is_dir()
            and rt_dir not in candidate_dirs
        ):
            candidate_dirs.append(rt_dir)
    except Exception:
        pass

    for pdir in candidate_dirs:
        exact_mod = pdir / f"{clean}-module"
        if exact_mod.is_dir():
            mfile = exact_mod / "manifest.yaml"
            return _read_manifest_name(mfile) or exact_mod.name

        for candidate_slug in (clean, clean.replace("_", "-")):
            if not _PLUGIN_CODE_PATTERN.match(candidate_slug):
                continue
            exact_dir = pdir / candidate_slug
            mfile = exact_dir / "manifest.yaml"
            if exact_dir.is_dir() and mfile.is_file():
                return _read_manifest_name(mfile) or exact_dir.name

        multi_matches = sorted(
            d
            for d in pdir.glob(f"{clean}-*-module")
            if d.is_dir() and _PLUGIN_CODE_PATTERN.match(d.name)
        )
        if not multi_matches:
            multi_matches = sorted(
                d
                for d in pdir.glob(f"{clean}-*")
                if d.is_dir()
                and (d / "manifest.yaml").is_file()
                and _PLUGIN_CODE_PATTERN.match(d.name)
            )
        if multi_matches:
            chosen = multi_matches[0]
            if manifest_parser is not None:
                try:
                    parsed = manifest_parser.parse(chosen.name)
                    pname = getattr(parsed, "name", None)
                    if isinstance(pname, str) and _PLUGIN_CODE_PATTERN.match(pname):
                        return pname
                except Exception:
                    pass
            mfile = chosen / "manifest.yaml"
            return _read_manifest_name(mfile) or chosen.name

    if clean in _KNOWN_PLUGIN_PREFIXES:
        known = _KNOWN_PLUGIN_PREFIXES[clean]
        if manifest_parser is not None:
            try:
                manifest_parser.parse(known)
                return known
            except Exception:
                try:
                    manifest_parser.parse(f"{clean}-module")
                    return f"{clean}-module"
                except Exception:
                    return known
        return known

    return f"{clean}-module"


def split_plugin_action(
    action: str,
    *,
    plugins_dir: Path | str | None = None,
    manifest_parser: Any = None,
) -> tuple[str, str] | None:
    """Tách action 2-part {prefix}.{workflow_id} → (plugin_code, workflow_id).

    Ưu tiên phân giải tên plugin thực tế trong `plugins/` (VD: `it` →
    `it-helpdesk-module`, `lab` → `lab-asset-module`), fallback `{prefix}-module`.
    Validate mỗi segment ^[a-z0-9_-]+$, chặn '../' và '/' (M3).
    """
    if not isinstance(action, str) or not action:
        return None
    if ".." in action or "/" in action or "\\" in action:
        return None
    parts = action.split(".")
    if len(parts) != 2 or not all(parts):
        return None
    if not all(_ACTION_SEGMENT_PATTERN.match(p) for p in parts):
        return None
    plugin_code = resolve_plugin_code(
        parts[0], plugins_dir=plugins_dir, manifest_parser=manifest_parser
    )
    return plugin_code, parts[1]
