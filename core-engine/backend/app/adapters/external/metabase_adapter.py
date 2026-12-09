# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# Outbound Adapter — Metabase BI Integration
# Secondary Adapter trong Hexagonal Architecture.
# Plugin Manager & Embed Sync gọi adapter này để import/delete dashboards và tạo signed embed URLs.

from __future__ import annotations

import asyncio
import copy
import logging
import re
import time
from typing import Any

import httpx
from jose import jwt

from app.core.domain.ports import AbstractAnalyticsPort
from app.core.use_cases.manifest_validator import PROHIBITED_NGSI_COLUMNS
from app.infrastructure.config import settings

logger = logging.getLogger(__name__)

# Số lần retry khi Metabase trả về 5xx
_MAX_RETRIES: int = 3
# Timeout mặc định cho các request tới Metabase
_DEFAULT_TIMEOUT: float = 30.0
# TTL mặc định cho embed URL (giây)
_EMBED_URL_TTL: int = 60

_TENANT_TAG_RE = re.compile(r"\{\{\s*tenant_id\s*\}\}", re.IGNORECASE)
_UUID_LIKE_RE = re.compile(r"^[0-9a-f-]{32,36}$", re.IGNORECASE)
_PROHIBITED_SQL_RE = re.compile(
    r"\b(" + "|".join(re.escape(c) for c in sorted(PROHIBITED_NGSI_COLUMNS)) + r")\b",
    re.IGNORECASE,
)


class MetabaseAdapterError(Exception):
    """Base exception cho MetabaseAdapter — bắt ở Use Case layer."""


class MetabaseDashboardNotFoundError(MetabaseAdapterError):
    """Dashboard không tồn tại trên Metabase."""


def _is_positive_int_id(value: Any) -> bool:
    s = str(value or "").strip()
    return s.isdigit() and int(s) > 0


def _clean_tenant_collection_name(tenant_label: str) -> str:
    raw = str(tenant_label or "").strip()
    if not raw:
        return ""
    if raw.lower().startswith("tenant "):
        return raw
    if _UUID_LIKE_RE.match(raw):
        return f"Tenant {raw[:8]}"
    return f"Tenant {raw}"


def _normalize_dashboard_parameters(raw_params: Any) -> list[dict[str, Any]]:
    params: list[dict[str, Any]] = []
    has_tenant_id = False
    if isinstance(raw_params, list):
        for p in raw_params:
            if not isinstance(p, dict):
                continue
            slug = str(p.get("slug") or p.get("id") or p.get("name") or "").strip()
            item = dict(p)
            if slug == "tenant_id":
                has_tenant_id = True
                item["id"] = str(item.get("id") or "tenant_id")
                item["name"] = str(item.get("name") or "Tenant ID")
                item["slug"] = "tenant_id"
                item["type"] = "string/="
            else:
                item.setdefault("id", slug or "param")
                item.setdefault("name", slug or "Parameter")
                item.setdefault("slug", slug or "param")
                item.setdefault("type", "string/=")
            params.append(item)
    if not has_tenant_id:
        params.append(
            {
                "id": "tenant_id",
                "name": "Tenant ID",
                "slug": "tenant_id",
                "type": "string/=",
            }
        )
    return params


def _extract_cards_spec(dashboard_json: dict[str, Any]) -> list[dict[str, Any]]:
    """Hỗ trợ cả `cards` (asset_overview.json) lẫn `dashcards` (hr_metrics.json)."""
    cards = dashboard_json.get("cards")
    if isinstance(cards, list) and cards:
        return [c for c in cards if isinstance(c, dict)]
    dashcards = dashboard_json.get("dashcards")
    if isinstance(dashcards, list) and dashcards:
        normalized: list[dict[str, Any]] = []
        for dc in dashcards:
            if not isinstance(dc, dict):
                continue
            inner = dc.get("card")
            if not isinstance(inner, dict):
                continue
            merged = dict(inner)
            for layout_k in ("row", "col", "size_x", "size_y"):
                if layout_k in dc and layout_k not in merged:
                    merged[layout_k] = dc[layout_k]
            normalized.append(merged)
        return normalized
    return []


def _sql_has_prohibited_columns(sql: str) -> bool:
    if not sql:
        return False
    return bool(_PROHIBITED_SQL_RE.search(sql))


def _prepare_card_payload(
    card_spec: dict[str, Any],
    database_id: int,
    collection_id: int | None,
) -> tuple[dict[str, Any], bool] | None:
    """Chuẩn hóa payload `POST /api/card` cho Metabase v0.49.

    Trả về `(card_payload, has_tenant_tag)` hoặc `None` nếu SQL chạm cột cấm NĐ 13/2023.
    """
    dq = copy.deepcopy(card_spec.get("dataset_query") or {})
    if not isinstance(dq, dict):
        dq = {}
    native = dq.get("native")
    sql = ""
    has_tenant_tag = False

    if isinstance(native, dict):
        sql = str(native.get("query") or "")
        if _sql_has_prohibited_columns(sql):
            logger.warning(
                "Bỏ qua card '%s' vì query chứa cột thuộc PROHIBITED_NGSI_COLUMNS",
                card_spec.get("name", "unknown"),
            )
            return None
        has_tenant_tag = bool(_TENANT_TAG_RE.search(sql))
        tags = native.get("template-tags")
        if not isinstance(tags, dict):
            tags = {}
        if has_tenant_tag:
            tags["tenant_id"] = {
                "id": "tenant_id",
                "name": "tenant_id",
                "display-name": "Tenant ID",
                "type": "text",
                "required": False,
            }
        else:
            tags.pop("tenant_id", None)
        native["template-tags"] = tags
        dq["native"] = native

    dq.setdefault("type", "native")
    dq["database"] = database_id

    payload: dict[str, Any] = {
        "name": str(card_spec.get("name") or "BI Card"),
        "display": str(card_spec.get("display") or "table"),
        "dataset_query": dq,
        "visualization_settings": copy.deepcopy(
            card_spec.get("visualization_settings") or {}
        ),
    }
    if card_spec.get("description"):
        payload["description"] = str(card_spec["description"])
    if collection_id is not None:
        payload["collection_id"] = collection_id
    return payload, has_tenant_tag


def _compute_grid_positions(
    created_cards: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Tính tọa độ lưới 24 cột Metabase gọn gàng cho `dashcards`."""
    dashcards: list[dict[str, Any]] = []
    scalar_cards = [
        c
        for c in created_cards
        if c["display"] == "scalar"
        and not all(k in c for k in ("row", "col", "size_x", "size_y"))
    ]
    n_scalars = len(scalar_cards)
    scalar_width = 6 if n_scalars >= 4 else (8 if n_scalars == 3 else 12)

    max_explicit_row = 0
    for item in created_cards:
        if all(k in item for k in ("row", "col", "size_x", "size_y")):
            max_explicit_row = max(
                max_explicit_row, int(item["row"]) + int(item["size_y"])
            )

    cur_row = max_explicit_row
    scalar_col = 0
    chart_row = cur_row + (4 if n_scalars > 0 else 0)
    chart_col = 0

    for idx, item in enumerate(created_cards):
        cid = item["card_id"]
        if all(k in item for k in ("row", "col", "size_x", "size_y")):
            r, c, sx, sy = (
                int(item["row"]),
                int(item["col"]),
                int(item["size_x"]),
                int(item["size_y"]),
            )
        elif item["display"] == "scalar":
            if scalar_col + scalar_width > 24:
                cur_row += 4
                scalar_col = 0
            r, c, sx, sy = cur_row, scalar_col, scalar_width, 4
            scalar_col += scalar_width
            chart_row = max(chart_row, r + sy)
        elif item["display"] == "table":
            if chart_col > 0:
                chart_row += 8
                chart_col = 0
            r, c, sx, sy = chart_row, 0, 24, 8
            chart_row += 8
        else:
            if chart_col + 12 > 24:
                chart_row += 8
                chart_col = 0
            r, c, sx, sy = chart_row, chart_col, 12, 8
            chart_col += 12

        param_mappings = (
            [
                {
                    "parameter_id": "tenant_id",
                    "card_id": cid,
                    "target": ["variable", ["template-tag", "tenant_id"]],
                }
            ]
            if item.get("has_tenant_tag")
            else []
        )
        dashcards.append(
            {
                "id": -(idx + 1),
                "card_id": cid,
                "row": r,
                "col": c,
                "size_x": sx,
                "size_y": sy,
                "visualization_settings": {},
                "parameter_mappings": param_mappings,
            }
        )
    return dashcards


class MetabaseAdapter(AbstractAnalyticsPort):
    """Secondary Adapter giao tiếp với Metabase BI Platform (tương thích v0.49+)."""

    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        self._base_url: str = (
            settings.METABASE_INTERNAL_URL or settings.METABASE_SITE_URL
        ).rstrip("/")
        public_url = getattr(settings, "METABASE_PUBLIC_URL", None)
        if not public_url or not isinstance(public_url, str):
            public_url = settings.METABASE_SITE_URL
        self._public_url: str = str(public_url).rstrip("/")
        self._embedding_key: str | None = (
            settings.METABASE_EMBEDDING_KEY or settings.METABASE_SECRET_KEY
        )
        self._api_key: str | None = getattr(settings, "METABASE_API_KEY", None) or None
        self._headers: dict[str, str] = {"Content-Type": "application/json"}
        self._session_token: str | None = None
        self._auth_mode: str | None = None
        self._postgres_db_id: int | None = None
        self._collection_cache: dict[str, int] = {}
        self._embedding_enabled: bool = False
        self._client = client or httpx.AsyncClient(headers=self._headers)

    async def aclose(self) -> None:
        """Đóng httpx client. Nên được gọi khi application shutdown."""
        await self._client.aclose()

    def _build_url(self, path: str) -> str:
        """Tạo URL đầy đủ từ base URL và path tương đối."""
        return f"{self._base_url}/api/{path.lstrip('/')}"

    async def _ensure_session(self) -> str | None:
        """Lấy session token hoặc API key để gọi Metabase Admin API (#734, #1007)."""
        if self._session_token is not None:
            return self._session_token

        # 1. Ưu tiên METABASE_API_KEY
        api_key = getattr(settings, "METABASE_API_KEY", None) or self._api_key
        if api_key and isinstance(api_key, str) and api_key.strip():
            self._api_key = api_key.strip()
            self._auth_mode = "api_key"
            self._session_token = self._api_key
            return self._session_token

        # 2. Đăng nhập qua POST /api/session bằng admin credentials
        admin_user = getattr(settings, "METABASE_ADMIN_USERNAME", None)
        admin_pass = getattr(settings, "METABASE_ADMIN_PASSWORD", None)
        if (
            admin_user
            and admin_pass
            and isinstance(admin_user, str)
            and isinstance(admin_pass, str)
        ):
            try:
                resp = await self._client.post(
                    f"{self._base_url}/api/session",
                    json={"username": admin_user, "password": admin_pass},
                    timeout=5.0,
                )
                if resp.status_code == 200:
                    token = resp.json().get("id")
                    if token:
                        self._auth_mode = "session"
                        self._session_token = str(token)
                        return self._session_token
            except Exception as e:
                logger.warning(
                    "Không thể xác thực với Metabase qua /api/session: %s", e
                )

        # 3. Fallback cho unit test khi chưa cấu hình API key / admin session
        if self._embedding_key:
            self._auth_mode = "fallback"
            self._session_token = self._embedding_key
            return self._session_token
        self._auth_mode = None
        return None

    async def _request_with_retry(
        self,
        method: str,
        url: str,
        *,
        json_data: dict[str, Any] | None = None,
        timeout: float = _DEFAULT_TIMEOUT,
    ) -> httpx.Response:
        """Gửi HTTP request tới Metabase: retry 5xx và auto re-login 1 lần khi 401."""
        session_token = await self._ensure_session()
        last_exc: Exception | None = None
        reauthed = False

        for attempt in range(1, _MAX_RETRIES + 1):
            try:
                headers = dict(self._headers)
                if session_token:
                    if self._auth_mode == "api_key":
                        headers["x-api-key"] = session_token
                    else:
                        headers["X-Metabase-Session"] = session_token

                response = await self._client.request(
                    method,
                    url,
                    headers=headers,
                    json=json_data,
                    timeout=timeout,
                    follow_redirects=False,
                )

                # Nếu session hết hạn (401) → xóa cache, đăng nhập lại 1 lần rồi thử lại
                if (
                    response.status_code == 401
                    and not reauthed
                    and (
                        self._auth_mode == "session"
                        or (
                            getattr(settings, "METABASE_ADMIN_USERNAME", None)
                            and getattr(settings, "METABASE_ADMIN_PASSWORD", None)
                        )
                    )
                ):
                    reauthed = True
                    self._session_token = None
                    self._auth_mode = None
                    session_token = await self._ensure_session()
                    if session_token:
                        retry_headers = dict(self._headers)
                        if self._auth_mode == "api_key":
                            retry_headers["x-api-key"] = session_token
                        else:
                            retry_headers["X-Metabase-Session"] = session_token
                        response = await self._client.request(
                            method,
                            url,
                            headers=retry_headers,
                            json=json_data,
                            timeout=timeout,
                            follow_redirects=False,
                        )

                if response.status_code >= 500:
                    logger.warning(
                        "Metabase returned 5xx, retrying",
                        extra={
                            "attempt": attempt,
                            "max_retries": _MAX_RETRIES,
                            "status": response.status_code,
                            "url": url,
                        },
                    )
                    last_exc = MetabaseAdapterError(
                        f"Metabase 5xx error: {response.status_code} "
                        f"— attempt {attempt}/{_MAX_RETRIES}"
                    )
                    await asyncio.sleep(2 ** (attempt - 1))
                    continue

                return response

            except httpx.TransportError as exc:
                logger.warning(
                    "Metabase connection error, retrying",
                    extra={"attempt": attempt, "error": str(exc)},
                )
                err_msg = f"Metabase connection failed: {exc}"
                last_exc = MetabaseAdapterError(err_msg)
                last_exc.__cause__ = exc
                await asyncio.sleep(2 ** (attempt - 1))

        raise last_exc or MetabaseAdapterError(
            "Metabase request failed after all retries"
        )

    async def get_postgres_database_id(self) -> int | None:
        """Tự động tra database_id PostgreSQL thực trên Metabase (bỏ qua Sample Database)."""
        if self._postgres_db_id is not None:
            return self._postgres_db_id
        try:
            resp = await self._request_with_retry("GET", self._build_url("database"))
        except Exception as exc:
            logger.warning("Không lấy được danh sách database trên Metabase: %s", exc)
            return None
        if resp.status_code != 200:
            logger.warning("GET /api/database trả về HTTP %s", resp.status_code)
            return None
        try:
            payload = resp.json()
        except Exception:
            return None
        items = payload.get("data") if isinstance(payload, dict) else payload
        if not isinstance(items, list):
            return None
        for db in items:
            if not isinstance(db, dict):
                continue
            if db.get("is_sample") is True:
                continue
            name_lower = str(db.get("name") or "").lower()
            if "sample" in name_lower:
                continue
            engine = str(db.get("engine") or "").lower()
            if engine in {"postgres", "postgresql"} and db.get("id") is not None:
                try:
                    self._postgres_db_id = int(db["id"])
                    return self._postgres_db_id
                except (TypeError, ValueError):
                    continue
        return None

    async def ensure_tenant_collection(self, tenant_label: str) -> int | None:
        """Tìm hoặc tạo Collection riêng trên Metabase cho từng tenant."""
        col_name = _clean_tenant_collection_name(tenant_label)
        if not col_name:
            return None
        if col_name in self._collection_cache:
            return self._collection_cache[col_name]
        try:
            resp = await self._request_with_retry("GET", self._build_url("collection"))
            if resp.status_code == 200:
                payload = resp.json()
                cols = payload.get("data") if isinstance(payload, dict) else payload
                if isinstance(cols, list):
                    for col in cols:
                        if not isinstance(col, dict):
                            continue
                        if (
                            str(col.get("name") or "").strip().lower()
                            == col_name.lower()
                        ):
                            cid = col.get("id")
                            if isinstance(cid, int) or str(cid).isdigit():
                                self._collection_cache[col_name] = int(cid)
                                return self._collection_cache[col_name]
            create_resp = await self._request_with_retry(
                "POST",
                self._build_url("collection"),
                json_data={"name": col_name, "color": "#509EE3"},
            )
            if create_resp.status_code in (200, 201):
                created = create_resp.json()
                cid = created.get("id")
                if cid is not None and (isinstance(cid, int) or str(cid).isdigit()):
                    self._collection_cache[col_name] = int(cid)
                    return self._collection_cache[col_name]
        except Exception as exc:
            logger.warning(
                "Không thể tạo/tái sử dụng collection '%s' trên Metabase: %s",
                col_name,
                exc,
            )
        return None

    async def _ensure_embedding_enabled(self) -> None:
        """Best-effort bật enable-embedding trên Metabase trước khi nhúng."""
        if self._embedding_enabled:
            return
        self._embedding_enabled = True
        try:
            await self._request_with_retry(
                "PUT",
                self._build_url("setting/enable-embedding"),
                json_data={"value": True},
            )
            if self._embedding_key:
                await self._request_with_retry(
                    "PUT",
                    self._build_url("setting/embedding-secret-key"),
                    json_data={"value": self._embedding_key},
                )
        except Exception as exc:
            logger.debug("Best-effort enable-embedding setting skipped: %s", exc)

    async def import_dashboard(
        self,
        dashboard_json: dict[str, Any],
        *,
        tenant_id: str | None = None,
        collection_id: int | None = None,
    ) -> str:
        """Import dashboard theo luồng 4 bước chuẩn Metabase v0.49 (Dashboard -> Cards -> Dashcards -> Embedding)."""
        cards_spec = _extract_cards_spec(dashboard_json)
        has_full_pipeline = (
            bool(cards_spec) or tenant_id is not None or collection_id is not None
        )

        target_collection_id = collection_id
        if target_collection_id is None and tenant_id:
            target_collection_id = await self.ensure_tenant_collection(str(tenant_id))

        normalized_params = _normalize_dashboard_parameters(
            dashboard_json.get("parameters")
        )

        if has_full_pipeline:
            create_payload: dict[str, Any] = {
                "name": str(dashboard_json.get("name") or "Proteus BI Dashboard"),
                "description": str(dashboard_json.get("description") or ""),
                "parameters": normalized_params,
            }
            if target_collection_id is not None:
                create_payload["collection_id"] = target_collection_id
        else:
            create_payload = dashboard_json

        url = self._build_url("dashboard")
        logger.info(
            "Creating dashboard on Metabase",
            extra={"dashboard_name": dashboard_json.get("name", "unknown")},
        )

        response = await self._request_with_retry("POST", url, json_data=create_payload)

        if response.status_code in (401, 403):
            logger.warning(
                "Metabase authentication failed (401/403). Dashboard import skipped.",
                extra={"dashboard_name": dashboard_json.get("name", "unknown")},
            )
            return "skipped-metabase-dashboard"

        if response.status_code not in (200, 201, 202):
            logger.error(
                "Failed to create Metabase dashboard",
                extra={"status": response.status_code, "body": response.text[:500]},
            )
            raise MetabaseAdapterError(
                f"Metabase import_dashboard failed: HTTP {response.status_code} "
                f"— {response.text[:200]}"
            )

        data = response.json()
        raw_id = data.get("id")
        if raw_id is None or raw_id == "":
            raise MetabaseAdapterError(
                "Metabase create_dashboard: response missing 'id' field"
            )

        dashboard_id = str(raw_id)
        if not has_full_pipeline:
            logger.info(
                "Metabase dashboard created",
                extra={
                    "dashboard_id": dashboard_id,
                    "dashboard_name": data.get("name"),
                },
            )
            return dashboard_id

        # Bước B: Tạo từng Card thật qua POST /api/card
        created_cards: list[dict[str, Any]] = []
        if cards_spec:
            db_id = await self.get_postgres_database_id()
            if db_id is None:
                logger.warning(
                    "Không tìm thấy PostgreSQL database_id trên Metabase, bỏ qua tạo cards cho dashboard %s",
                    dashboard_id,
                )
            else:
                card_url = self._build_url("card")
                for card_spec in cards_spec:
                    prepared = _prepare_card_payload(
                        card_spec, db_id, target_collection_id
                    )
                    if prepared is None:
                        continue
                    card_payload, has_tenant_tag = prepared
                    c_resp = await self._request_with_retry(
                        "POST", card_url, json_data=card_payload
                    )
                    if c_resp.status_code not in (200, 201):
                        logger.warning(
                            "Không tạo được card '%s' (HTTP %s): %s",
                            card_payload.get("name"),
                            c_resp.status_code,
                            c_resp.text[:200],
                        )
                        continue
                    c_data = c_resp.json()
                    cid = c_data.get("id")
                    if cid is None:
                        continue
                    entry: dict[str, Any] = {
                        "card_id": int(cid),
                        "display": card_payload["display"],
                        "has_tenant_tag": has_tenant_tag,
                    }
                    for layout_k in ("row", "col", "size_x", "size_y"):
                        if layout_k in card_spec:
                            entry[layout_k] = card_spec[layout_k]
                    created_cards.append(entry)

        # Bước C & D: Gắn dashcards (lưới 24 cột) + bật Signed Embedding
        await self._ensure_embedding_enabled()
        dashcards = _compute_grid_positions(created_cards) if created_cards else []
        put_payload: dict[str, Any] = {
            "parameters": normalized_params,
            "enable_embedding": True,
            "embedding_params": {"tenant_id": "locked"},
        }
        if dashcards:
            put_payload["dashcards"] = dashcards

        put_resp = await self._request_with_retry(
            "PUT",
            self._build_url(f"dashboard/{dashboard_id}"),
            json_data=put_payload,
        )
        if put_resp.status_code not in (200, 201, 204):
            logger.warning(
                "PUT /api/dashboard/%s trả về HTTP %s: %s",
                dashboard_id,
                put_resp.status_code,
                put_resp.text[:200],
            )

        logger.info(
            "Metabase dashboard provisioned with %d cards",
            len(created_cards),
            extra={"dashboard_id": dashboard_id, "dashboard_name": data.get("name")},
        )
        return dashboard_id

    async def delete_dashboard(self, dashboard_id: str) -> None:
        """Xóa an toàn dashboard (và dọn các card gắn trên dashboard để tránh card mồ côi)."""
        raw_id = str(dashboard_id or "").strip()
        if not raw_id.isdigit():
            logger.debug(
                "Bỏ qua delete_dashboard cho ID không phải số: %s", dashboard_id
            )
            return

        url = self._build_url(f"dashboard/{raw_id}")
        logger.info("Deleting Metabase dashboard", extra={"dashboard_id": raw_id})

        # Dọn orphan cards trước khi xóa dashboard
        card_ids: list[int] = []
        get_resp = await self._request_with_retry("GET", url)
        if get_resp.status_code == 404:
            logger.warning(
                "Dashboard not found on Metabase during delete (already removed?)",
                extra={"dashboard_id": raw_id},
            )
            return
        if get_resp.status_code == 200:
            try:
                d_data = get_resp.json()
                raw_cards = d_data.get("dashcards") or d_data.get("ordered_cards") or []
                for dc in raw_cards:
                    if not isinstance(dc, dict):
                        continue
                    cid = dc.get("card_id") or (
                        dc.get("card", {}).get("id")
                        if isinstance(dc.get("card"), dict)
                        else None
                    )
                    if cid is not None and str(cid).isdigit():
                        card_ids.append(int(cid))
            except Exception:
                card_ids = []

        for cid in card_ids:
            try:
                await self._request_with_retry("DELETE", self._build_url(f"card/{cid}"))
            except Exception as exc:
                logger.warning("Không xóa được card %s: %s", cid, exc)

        response = await self._request_with_retry("DELETE", url)

        if response.status_code == 404:
            logger.warning(
                "Dashboard not found on Metabase during delete (already removed?)",
                extra={"dashboard_id": raw_id},
            )
            return

        if response.status_code not in (200, 204):
            raise MetabaseAdapterError(
                f"Metabase delete_dashboard failed: HTTP {response.status_code} "
                f"— {response.text[:200]}"
            )

        logger.info("Dashboard deleted successfully", extra={"dashboard_id": raw_id})

    def get_embed_url(
        self,
        dashboard_id: str,
        tenant_id: str,
        *,
        ttl: int = _EMBED_URL_TTL,
    ) -> str:
        """Tạo signed embed URL cho Metabase dashboard (locked parameter tenant_id)."""
        if not self._embedding_key:
            raise MetabaseAdapterError("METABASE_EMBEDDING_KEY is not configured.")

        payload = {
            "resource": {"dashboard": int(dashboard_id)},
            "params": {"tenant_id": tenant_id},
            "exp": int(time.time()) + ttl,
        }

        token = jwt.encode(
            payload,
            self._embedding_key,
            algorithm="HS256",
        )

        embed_url = (
            f"{self._public_url}/embed/dashboard/{token}#bordered=true&titled=true"
        )

        logger.debug(
            "Generated Metabase embed URL",
            extra={
                "dashboard_id": dashboard_id,
                "tenant_id": tenant_id,
                "ttl": ttl,
            },
        )
        return embed_url
