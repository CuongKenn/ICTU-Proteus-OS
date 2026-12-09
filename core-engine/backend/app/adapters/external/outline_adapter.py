# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

import logging
from typing import Any

import httpx

from app.core.domain.ports import AbstractDocumentSourcePort
from app.infrastructure.config import settings

logger = logging.getLogger(__name__)


class OutlineAdapterError(Exception):
    pass


PARA_SPACE_DEFINITIONS: tuple[dict[str, str], ...] = (
    {
        "key": "projects",
        "name": "1. Projects",
        "description": "Dự án & mục tiêu ngắn hạn đang triển khai",
    },
    {
        "key": "areas",
        "name": "2. Areas",
        "description": "Quy trình chuẩn & trách nhiệm phòng ban thường trực",
    },
    {
        "key": "resources",
        "name": "3. Resources",
        "description": "Tài liệu tham khảo, biểu mẫu & cẩm nang",
    },
    {
        "key": "archives",
        "name": "4. Archives",
        "description": "Hồ sơ dự án & quy định cũ lưu trữ",
    },
)


class OutlineAdapter(AbstractDocumentSourcePort):
    """
    Adapter để tương tác với Outline API.
    Sử dụng để lấy danh sách tài liệu cho RAG Ingestion Pipeline và publish tài liệu.
    """

    def __init__(self, client: httpx.AsyncClient | None = None):
        self._client = client
        self.base_url = str(getattr(settings, "OUTLINE_URL", "") or "").rstrip("/")
        raw_public = getattr(settings, "outline_public_base", self.base_url)
        self.public_base_url = (
            raw_public.rstrip("/")
            if isinstance(raw_public, str) and raw_public
            else self.base_url
        )
        self.api_key = settings.OUTLINE_API_KEY
        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        if self.base_url.startswith("http://") and self.public_base_url.startswith(
            "https://"
        ):
            # Outline production chạy FORCE_HTTPS=true (koa-sslify): gọi nội bộ qua HTTP
            # cần X-Forwarded-Proto=https để tránh bị từ chối 405 Method Not Allowed.
            self.headers["X-Forwarded-Proto"] = "https"

    async def aclose(self) -> None:
        if self._client:
            await self._client.aclose()

    async def _post_with_client(
        self,
        client: httpx.AsyncClient,
        url: str,
        payload: dict[str, Any],
        *,
        timeout: float,
    ) -> httpx.Response:
        response = await client.post(
            url, headers=self.headers, json=payload, timeout=timeout
        )
        if (
            getattr(response, "status_code", None) == 405
            and self.base_url.startswith("http://")
            and "X-Forwarded-Proto" not in self.headers
        ):
            self.headers["X-Forwarded-Proto"] = "https"
            response = await client.post(
                url, headers=self.headers, json=payload, timeout=timeout
            )
        response.raise_for_status()
        return response

    async def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        """POST tới Outline API, trả JSON gốc (đã raise nếu lỗi)."""
        url = f"{self.base_url}{path}"
        try:
            if self._client is not None:
                response = await self._post_with_client(
                    self._client, url, payload, timeout=15.0
                )
                return response.json()
            async with httpx.AsyncClient() as client:
                response = await self._post_with_client(
                    client, url, payload, timeout=15.0
                )
                return response.json()
        except httpx.HTTPError as e:
            logger.error("Outline API error (%s): %s", path, e)
            raise OutlineAdapterError(f"Failed to call {path}: {str(e)}") from e

    async def list_collections(self) -> list[dict[str, Any]]:
        """Lấy toàn bộ danh sách collections (hỗ trợ phân trang Outline API)."""
        if not self.api_key:
            return []
        limit = 100
        offset = 0
        all_items: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        for _ in range(10):
            payload: dict[str, Any] = {"limit": limit}
            if offset > 0:
                payload["offset"] = offset
            data = await self._post("/api/collections.list", payload)
            batch = data.get("data") or []
            if not batch:
                break
            for item in batch:
                item_id = str(item.get("id") or "")
                if item_id and item_id in seen_ids:
                    continue
                if item_id:
                    seen_ids.add(item_id)
                all_items.append(item)
            next_path = (data.get("pagination") or {}).get("nextPath")
            if len(batch) < limit or not next_path:
                break
            offset += limit
        return all_items

    async def create_collection(
        self,
        name: str,
        description: str = "",
        permission: str | None = "read_write",
    ) -> dict[str, Any]:
        """Tạo một collection mới trên Outline Wiki (`POST /api/collections.create`)."""
        if not self.api_key:
            raise OutlineAdapterError("OUTLINE_API_KEY chưa cấu hình.")
        clean_name = (name or "").strip()
        if not clean_name:
            raise OutlineAdapterError("Tên collection không được để trống.")
        payload: dict[str, Any] = {"name": clean_name}
        if description:
            payload["description"] = description
        if permission:
            payload["permission"] = permission
        data = (await self._post("/api/collections.create", payload)).get("data") or {}
        raw_url = data.get("url", "")
        full_url = (
            raw_url
            if raw_url.startswith("http")
            else (f"{self.public_base_url}{raw_url}" if raw_url else "")
        )
        return {
            "id": data.get("id"),
            "name": data.get("name", clean_name),
            "description": data.get("description", description),
            "url": full_url,
        }

    def _build_local_para_spaces(
        self, tenant_id: str, tenant_name: str = ""
    ) -> list[dict[str, Any]]:
        """Trả danh sách 4 không gian P.A.R.A cục bộ khi Outline chưa cấu hình."""
        tid = str(tenant_id).strip()
        org_suffix = (
            f" ({tenant_name.strip()})" if tenant_name and tenant_name.strip() else ""
        )
        return [
            {
                "key": spec["key"],
                "name": spec["name"],
                "description": f"{spec['description']}{org_suffix}",
                "collection_id": f"{tid}:para:{spec['key']}",
                "tenant_id": tid,
                "mode": "local_para",
                "url": "",
            }
            for spec in PARA_SPACE_DEFINITIONS
        ]

    @staticmethod
    def _unescape_markdown(raw: Any) -> str:
        """Chuẩn hóa ký tự escape Markdown do Outline tự chèn (VD: `\\[tenant:...\\]`)."""
        text = str(raw or "")
        return (
            text.replace(r"\[", "[")
            .replace(r"\]", "]")
            .replace(r"\_", "_")
            .replace(r"\-", "-")
        )

    @classmethod
    def _match_tenant_para_collection(
        cls,
        collections: list[dict[str, Any]],
        *,
        tenant_id: str,
        space_name: str,
    ) -> dict[str, Any] | None:
        tid = str(tenant_id or "").strip()
        if not tid:
            for coll in collections:
                desc = cls._unescape_markdown(coll.get("description")).strip()
                cname = cls._unescape_markdown(coll.get("name")).strip()
                if "[tenant:" not in desc and cname == space_name:
                    return coll
            return None

        tenant_tag = f"[tenant:{tid}]"
        # Chỉ khớp collection mang định danh của đúng tenant (chống rò rỉ #883)
        for coll in collections:
            desc = cls._unescape_markdown(coll.get("description")).strip()
            cname = cls._unescape_markdown(coll.get("name")).strip()
            has_marker = tenant_tag in desc or tenant_tag in cname
            if not has_marker and len(tid) >= 4 and "[tenant:" not in desc:
                has_marker = (
                    f"tenant:{tid}" in desc
                    or f"tenant:{tid}" in cname
                    or f"({tid})" in cname
                    or f"— {tid}" in desc
                )
            if has_marker and cname.startswith(space_name):
                return coll
        return None

    async def get_para_spaces(
        self, tenant_id: str, tenant_name: str = ""
    ) -> list[dict[str, Any]]:
        """Lấy trạng thái 4 không gian P.A.R.A hiện tại của tenant."""
        tid = str(tenant_id).strip()
        if not self.api_key:
            return self._build_local_para_spaces(tid, tenant_name)
        try:
            existing = await self.list_collections()
        except Exception as exc:
            logger.warning(
                "Outline unavailable when listing P.A.R.A spaces for tenant %s: %s",
                tid,
                exc,
            )
            return self._build_local_para_spaces(tid, tenant_name)

        matched_spaces: list[dict[str, Any]] = []
        for spec in PARA_SPACE_DEFINITIONS:
            found = self._match_tenant_para_collection(
                existing, tenant_id=tid, space_name=spec["name"]
            )
            if not found or not found.get("id"):
                return self._build_local_para_spaces(tid, tenant_name)
            raw_url = str(found.get("url") or "")
            full_url = (
                raw_url
                if raw_url.startswith("http")
                else (f"{self.public_base_url}{raw_url}" if raw_url else "")
            )
            matched_spaces.append(
                {
                    "key": spec["key"],
                    "name": spec["name"],
                    "description": spec["description"],
                    "collection_id": str(found["id"]),
                    "tenant_id": tid,
                    "mode": "outline",
                    "url": full_url,
                }
            )
        return matched_spaces

    async def bootstrap_para_collections(
        self, tenant_id: str, tenant_name: str = ""
    ) -> list[dict[str, Any]]:
        """Khởi tạo idempotent 4 không gian chuẩn P.A.R.A riêng cho tenant (#875).

        Nếu chưa cấu hình OUTLINE_API_KEY hoặc Outline không phản hồi, trả fallback
        `local_para` (`collection_id = "{tenant_id}:para:{key}"`) an toàn 100%.
        """
        tid = str(tenant_id).strip()
        if not self.api_key:
            return self._build_local_para_spaces(tid, tenant_name)

        try:
            existing = await self.list_collections()
            org_label = (
                f" — {tenant_name.strip()}"
                if tenant_name and tenant_name.strip()
                else ""
            )
            tenant_tag = f"[tenant:{tid}]"
            results: list[dict[str, Any]] = []

            for spec in PARA_SPACE_DEFINITIONS:
                found = self._match_tenant_para_collection(
                    existing, tenant_id=tid, space_name=spec["name"]
                )
                if found and found.get("id"):
                    coll_id = str(found["id"])
                    if "permission" in found and found.get("permission") is None:
                        try:
                            await self._post(
                                "/api/collections.update",
                                {"id": coll_id, "permission": "read_write"},
                            )
                        except Exception as perm_exc:
                            logger.warning(
                                "Không thể nâng cấp quyền read_write cho collection %s: %s",
                                coll_id,
                                perm_exc,
                            )
                    raw_url = str(found.get("url") or "")
                    full_url = (
                        raw_url
                        if raw_url.startswith("http")
                        else (f"{self.public_base_url}{raw_url}" if raw_url else "")
                    )
                else:
                    coll_name = (
                        f"{spec['name']} ({tenant_name.strip()})"
                        if tenant_name and tenant_name.strip()
                        else spec["name"]
                    )
                    coll_desc = f"{spec['description']}{org_label} {tenant_tag}"
                    created = await self.create_collection(
                        name=coll_name,
                        description=coll_desc,
                    )
                    coll_id = str(created.get("id") or f"{tid}:para:{spec['key']}")
                    full_url = str(created.get("url") or "")

                results.append(
                    {
                        "key": spec["key"],
                        "name": spec["name"],
                        "description": spec["description"],
                        "collection_id": coll_id,
                        "tenant_id": tid,
                        "mode": "outline",
                        "url": full_url,
                    }
                )
            return results
        except Exception as exc:
            logger.warning(
                "Outline P.A.R.A bootstrap fallback to local_para for tenant %s: %s",
                tid,
                exc,
            )
            return self._build_local_para_spaces(tid, tenant_name)

    async def ensure_para_spaces(
        self, tenant_id: str, tenant_name: str = ""
    ) -> list[dict[str, Any]]:
        """Đảm bảo idempotent 4 không gian P.A.R.A trên Outline / Local (#883)."""
        return await self.bootstrap_para_collections(
            tenant_id=tenant_id, tenant_name=tenant_name
        )

    async def publish_document(
        self,
        title: str,
        text: str,
        *,
        collection_id: str | None = None,
        parent_document_id: str | None = None,
        publish: bool = True,
    ) -> dict[str, Any]:
        """Tạo document mới trên Outline (documents.create)."""
        if not self.api_key:
            raise OutlineAdapterError("OUTLINE_API_KEY chưa cấu hình.")

        coll = (collection_id or "").strip()
        if not coll:
            raise OutlineAdapterError(
                "collection_id là bắt buộc để đảm bảo cô lập dữ liệu giữa các tổ chức."
            )

        payload: dict[str, Any] = {
            "title": title,
            "text": text,
            "collectionId": coll,
            "publish": publish,
        }
        if parent_document_id:
            payload["parentDocumentId"] = parent_document_id

        data = (await self._post("/api/documents.create", payload)).get("data") or {}
        url_id = data.get("urlId", "")
        return {
            "id": data.get("id"),
            "url": f"{self.public_base_url}/doc/{url_id}" if url_id else "",
            "title": data.get("title", title),
        }

    async def list_documents(
        self, collection_id: str | None = None, offset: int = 0, limit: int = 100
    ) -> list[dict[str, Any]]:
        """
        Lấy danh sách documents từ Outline.
        """
        if not self.api_key:
            logger.warning("OUTLINE_API_KEY is not set. Skipping document fetch.")
            return []
        if collection_id and ":para:" in str(collection_id):
            return []

        url = f"{self.base_url}/api/documents.list"
        payload = {"offset": offset, "limit": limit}
        if collection_id:
            payload["collectionId"] = collection_id

        if self._client is not None:
            try:
                response = await self._post_with_client(
                    self._client, url, payload, timeout=10.0
                )
                data = response.json().get("data", [])
                for doc in data:
                    url_id = doc.get("urlId", "")
                    doc["source_url"] = (
                        f"{self.public_base_url}/doc/{url_id}" if url_id else ""
                    )
                return data
            except httpx.HTTPError as e:
                logger.error("Outline API error: %s", e)
                raise OutlineAdapterError(f"Failed to fetch documents: {str(e)}") from e

        async with httpx.AsyncClient() as client:
            try:
                response = await self._post_with_client(
                    client, url, payload, timeout=10.0
                )
                data = response.json().get("data", [])
                for doc in data:
                    url_id = doc.get("urlId", "")
                    doc["source_url"] = (
                        f"{self.public_base_url}/doc/{url_id}" if url_id else ""
                    )
                return data
            except httpx.HTTPError as e:
                logger.error("Outline API error: %s", e)
                raise OutlineAdapterError(f"Failed to fetch documents: {str(e)}") from e

    async def suspend_user_by_email(self, email: str) -> dict[str, Any]:
        """Tạm đình chỉ tài khoản Outline Wiki theo email khi nhân sự nghỉ việc."""
        if not self.api_key:
            return {"status": "skipped", "detail": "OUTLINE_API_KEY chưa cấu hình"}
        clean_email = (email or "").strip().lower()
        if not clean_email:
            return {"status": "skipped", "detail": "Thiếu email người dùng"}
        resp = await self._post("/api/users.list", {"query": clean_email, "limit": 10})
        users = resp.get("data") or []
        matched = next(
            (
                u
                for u in users
                if str(u.get("email") or "").strip().lower() == clean_email
            ),
            None,
        )
        if not matched or not matched.get("id"):
            return {
                "status": "not_found",
                "detail": "Không có tài khoản Outline tương ứng",
            }
        outline_uid = str(matched["id"])
        await self._post("/api/users.suspend", {"id": outline_uid})
        return {
            "status": "revoked",
            "external_id": outline_uid,
            "detail": "Đã đình chỉ tài khoản Outline Wiki",
        }
