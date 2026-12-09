import asyncio
import logging
import os
import threading
import uuid
from typing import Any

from qdrant_client import AsyncQdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    MatchValue,
    PointStruct,
    VectorParams,
)

from app.core.domain.ports import AbstractVectorDBPort
from app.infrastructure.config import settings

# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

_REAL_ASYNC_QDRANT_CLIENT = AsyncQdrantClient


logger = logging.getLogger(__name__)

_REQUIRED_CITATION_FIELDS: tuple[str, ...] = ("doc_title", "source_url", "chunk_index")

QDRANT_MODEL_INIT_TIMEOUT_S = 60.0
QDRANT_SEARCH_TIMEOUT_S = 30.0
QDRANT_UPSERT_TIMEOUT_S = 120.0


def _parse_chunk_index(raw_value: Any) -> int | None:
    if isinstance(raw_value, bool):
        return None
    if isinstance(raw_value, int):
        return raw_value if raw_value >= 0 else None
    if isinstance(raw_value, str) and raw_value.strip().isdigit():
        return int(raw_value.strip())
    return None


def normalize_citation(
    hit: dict[str, Any], *, drop_incomplete: bool = True
) -> dict[str, Any] | None:
    """Chuẩn hóa metadata citation (bắt buộc doc_title, source_url, chunk_index).

    Nếu thiếu trường bắt buộc:
    - drop_incomplete=True -> ghi log và loại bỏ (trả None).
    - drop_incomplete=False -> trả dict kèm `incomplete=True` và `missing_fields`.
    """
    if not isinstance(hit, dict):
        return None
    meta = hit.get("metadata") if isinstance(hit.get("metadata"), dict) else {}
    doc_title = str(
        meta.get("doc_title") or meta.get("title") or hit.get("doc_title") or ""
    ).strip()
    source_url = str(
        meta.get("source_url") or meta.get("url") or hit.get("source_url") or ""
    ).strip()
    chunk_index = _parse_chunk_index(meta.get("chunk_index", hit.get("chunk_index")))

    missing: list[str] = []
    if not doc_title:
        missing.append("doc_title")
    if not source_url:
        missing.append("source_url")
    if chunk_index is None:
        missing.append("chunk_index")

    normalized: dict[str, Any] = {
        "document": hit.get("document"),
        "score": hit.get("score"),
        "doc_title": doc_title or None,
        "source_url": source_url or None,
        "chunk_index": chunk_index,
        "para_space": meta.get("para_space") or hit.get("para_space"),
        "document_id": meta.get("document_id") or hit.get("document_id"),
    }
    if missing:
        logger.warning(
            "Citation thiếu metadata bắt buộc (%s): %s",
            ", ".join(missing),
            doc_title or source_url or "unknown",
        )
        if drop_incomplete:
            return None
        normalized["incomplete"] = True
        normalized["missing_fields"] = missing
    return normalized


def filter_valid_citations(
    hits: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], int]:
    """Lọc danh sách hits chỉ giữ các citation có đủ doc_title, source_url, chunk_index."""
    valid: list[dict[str, Any]] = []
    dropped = 0
    for h in hits or []:
        norm = normalize_citation(h, drop_incomplete=True)
        if norm is None:
            dropped += 1
        else:
            valid.append(norm)
    return valid, dropped


# M14: cache TextEmbedding theo model (singleton) — tránh load lại model
# nặng mỗi query. Khóa thread-safe cho tạo model sync trong to_thread.
_EMBEDDER_CACHE: dict[str, Any] = {}
_EMBEDDER_LOCK = threading.Lock()


def _fastembed_cache_dir() -> str | None:
    """Trả về đường dẫn cache FastEmbed từ env (nếu được cấu hình)."""
    val = os.environ.get("FASTEMBED_CACHE_PATH", "").strip()
    return val or None


def _fastembed_threads() -> int:
    """Giới hạn số thread ONNX cho FastEmbed để tránh nghẽn CPU & phình RAM."""
    raw = os.environ.get("FASTEMBED_THREADS", "2").strip()
    try:
        val = int(raw)
    except ValueError:
        val = 2
    return max(1, min(val, 8))


def _call_set_model(
    client: Any, method_name: str, model_name: str, cache_dir: str | None
) -> None:
    """Gọi `set_model`/`set_sparse_model` kèm `cache_dir` khi hỗ trợ."""
    fn = getattr(client, method_name)
    if cache_dir is not None:
        try:
            fn(model_name, cache_dir=cache_dir)
            return
        except TypeError:
            pass
    fn(model_name)


class QdrantAdapterError(Exception):
    pass


class QdrantAdapter(AbstractVectorDBPort):
    """
    Adapter cho Qdrant Vector Database sử dụng tính năng Hybrid Search (Dense + BM25)
    thông qua thư viện qdrant-client với fastembed.
    Tham chiếu: ADR-002
    """

    def __init__(self, qdrant_client: AsyncQdrantClient | None = None):
        # Khởi tạo AsyncQdrantClient hoặc sử dụng instance dùng chung.
        # Embedding models được cấu hình LAZY ở lần dùng đầu tiên: __init__
        # tuyệt đối không raise để 1 RAG hỏng không kéo sập cả /ai/command.
        self._qdrant_url = settings.QDRANT_URL
        self.client = qdrant_client or AsyncQdrantClient(url=self._qdrant_url)
        self.dense_model = settings.QDRANT_DENSE_MODEL
        self.sparse_model = "Qdrant/bm25"
        self.collection_name = "knowledge_base"
        self._collection_ensured = False
        self._collection_lock = asyncio.Lock()
        self._models_ensured = False
        self._models_lock = threading.Lock()
        self._hybrid = False
        self._embedder = None
        self._vector_name: str | None = None
        self._vector_name_resolved = False
        self.model_init_timeout = QDRANT_MODEL_INIT_TIMEOUT_S
        self.search_timeout = QDRANT_SEARCH_TIMEOUT_S
        self.upsert_timeout = QDRANT_UPSERT_TIMEOUT_S

    def _is_real_client(self) -> bool:
        """True với AsyncQdrantClient thật (production) — dùng 1 singleton TextEmbedding."""
        return isinstance(self.client, _REAL_ASYNC_QDRANT_CLIENT)

    async def aclose(self) -> None:
        """Đóng kết nối Qdrant client."""
        await self.client.close()

    def _ensure_models(self) -> None:
        """Cấu hình embedding models (chạy 1 lần, thread-safe, lazy).

        Với client thật ở production: dùng duy nhất singleton `TextEmbedding`
        trong `_EMBEDDER_CACHE` (dense-only) để KHÔNG nạp trùng nhiều bản model
        1.1 GB khi `Qdrant/bm25` không được hỗ trợ. Với mock client trong test:
        giữ tương thích `set_model` / `set_sparse_model`.
        """
        if self._models_ensured:
            return
        with self._models_lock:
            if self._models_ensured:
                return
            if self._is_real_client():
                self._hybrid = False
                self._models_ensured = True
                return

            cache_dir = _fastembed_cache_dir()
            try:
                _call_set_model(self.client, "set_model", self.dense_model, cache_dir)
            except Exception as e:
                raise QdrantAdapterError(
                    f"Embedding model '{self.dense_model}' không khả dụng: {e}"
                ) from e

            self._hybrid = False
            try:
                _call_set_model(
                    self.client, "set_sparse_model", self.sparse_model, cache_dir
                )
                self._hybrid = True
            except Exception as e:
                logger.warning(
                    "Sparse model '%s' không khả dụng, dùng dense-only: %s",
                    self.sparse_model,
                    e,
                )
            self._models_ensured = True

    async def _ensure_models_async(self) -> None:
        """Nạp cấu hình model embedding trong thread pool kèm timeout bảo vệ event loop."""
        if self._models_ensured:
            return
        try:
            await asyncio.wait_for(
                asyncio.to_thread(self._ensure_models),
                timeout=self.model_init_timeout,
            )
        except TimeoutError as e:
            raise QdrantAdapterError(
                f"Khởi tạo model embedding quá thời gian ({self.model_init_timeout}s)."
            ) from e

    def _get_embedder_sync(self) -> Any:
        """Lấy (hoặc tạo) TextEmbedding singleton cho dense_model — chạy sync."""
        cached = _EMBEDDER_CACHE.get(self.dense_model)
        if cached is not None:
            return cached
        if self._embedder is not None:
            _EMBEDDER_CACHE[self.dense_model] = self._embedder
            return self._embedder
        from fastembed import TextEmbedding

        cache_dir = _fastembed_cache_dir()
        threads = _fastembed_threads()
        with _EMBEDDER_LOCK:
            # Double-check sau khi giữ lock.
            cached = _EMBEDDER_CACHE.get(self.dense_model)
            if cached is not None:
                self._embedder = cached
                return cached
            kwargs: dict[str, Any] = {"threads": threads}
            if cache_dir is not None:
                kwargs["cache_dir"] = cache_dir
            try:
                embedder = TextEmbedding(self.dense_model, **kwargs)
            except TypeError:
                kwargs.pop("threads", None)
                if kwargs:
                    try:
                        embedder = TextEmbedding(self.dense_model, **kwargs)
                    except TypeError:
                        embedder = TextEmbedding(self.dense_model)
                else:
                    embedder = TextEmbedding(self.dense_model)
            _EMBEDDER_CACHE[self.dense_model] = embedder
            self._embedder = embedder
            return embedder

    async def _dense_vector(self, text: str) -> list[float]:
        """Embed 1 câu query bằng singleton TextEmbedding trong thread pool."""
        try:
            embedder = await asyncio.wait_for(
                asyncio.to_thread(self._get_embedder_sync),
                timeout=self.model_init_timeout,
            )
        except TimeoutError as e:
            raise QdrantAdapterError(
                f"Nạp model embedding quá thời gian ({self.model_init_timeout}s)."
            ) from e

        def _embed_once() -> Any:
            return next(iter(embedder.embed([text])))

        try:
            vec = await asyncio.wait_for(
                asyncio.to_thread(_embed_once),
                timeout=self.search_timeout,
            )
        except TimeoutError as e:
            raise QdrantAdapterError(
                f"Tính embedding query quá thời gian ({self.search_timeout}s)."
            ) from e
        return vec.tolist() if hasattr(vec, "tolist") else list(vec)

    async def _dense_vectors_batch(self, texts: list[str]) -> list[list[float]]:
        """Embed danh sách chunks bằng singleton TextEmbedding trong thread pool."""
        if not texts:
            return []
        try:
            embedder = await asyncio.wait_for(
                asyncio.to_thread(self._get_embedder_sync),
                timeout=self.model_init_timeout,
            )
        except TimeoutError as e:
            raise QdrantAdapterError(
                f"Nạp model embedding quá thời gian ({self.model_init_timeout}s)."
            ) from e

        def _embed_batch() -> list[list[float]]:
            return [
                v.tolist() if hasattr(v, "tolist") else list(v)
                for v in embedder.embed(texts)
            ]

        try:
            return await asyncio.wait_for(
                asyncio.to_thread(_embed_batch),
                timeout=self.upsert_timeout,
            )
        except TimeoutError as e:
            raise QdrantAdapterError(
                f"Tính embedding tài liệu quá thời gian ({self.upsert_timeout}s)."
            ) from e

    async def _resolve_vector_name(self) -> str | None:
        """Tên named-vector cho search dense-only (VD: fast-paraphrase-...).

        Collection do fastembed tạo dùng named vectors; search không kèm
        `using` → Qdrant 400 "Vector params for  are not specified".
        Cache theo instance; collection unnamed (VectorParams) → None.
        """
        if self._vector_name_resolved:
            return self._vector_name
        try:
            info = await self.client.get_collection(self.collection_name)
            vectors = getattr(
                getattr(getattr(info, "config", None), "params", None), "vectors", None
            )
            if isinstance(vectors, dict) and vectors:
                slug = self.dense_model.lower().replace("/", "-").replace("_", "-")
                for name in vectors:
                    norm = str(name).lower().replace("_", "-")
                    if slug in norm or norm in slug:
                        self._vector_name = str(name)
                        break
                else:
                    self._vector_name = str(next(iter(vectors)))
        except Exception as e:
            logger.warning("Không resolve được vector name, thử unnamed: %s", e)
        self._vector_name_resolved = True
        return self._vector_name

    async def _ensure_collection_exists(self):
        """Khởi tạo collection nếu chưa tồn tại (thread-safe, không gọi recreate khi đã tồn tại)."""
        await self._ensure_models_async()
        if getattr(self, "_collection_ensured", False):
            return
        async with self._collection_lock:
            if getattr(self, "_collection_ensured", False):
                return
            exists = await self.client.collection_exists(self.collection_name)
            if not exists:
                logger.info("Creating Qdrant collection: %s", self.collection_name)
                if self._is_real_client():
                    dim = len(await self._dense_vector("init"))
                    vec_name = f"fast-{self.dense_model.split('/')[-1].lower()}"
                    await self.client.create_collection(
                        collection_name=self.collection_name,
                        vectors_config={
                            vec_name: VectorParams(size=dim, distance=Distance.COSINE)
                        },
                    )
                    self._vector_name = vec_name
                    self._vector_name_resolved = True
                elif self._hybrid:
                    await self.client.recreate_collection(
                        collection_name=self.collection_name,
                        vectors_config=self.client.get_fastembed_vector_params(),
                        sparse_vectors_config=self.client.get_fastembed_sparse_vector_params(),
                    )
                else:
                    await self.client.recreate_collection(
                        collection_name=self.collection_name,
                        vectors_config=self.client.get_fastembed_vector_params(),
                    )
            self._collection_ensured = True

    async def upsert_vectors(
        self, tenant_id: str, chunks: list[str], metadatas: list[dict[str, Any]]
    ) -> None:
        """
        Lưu embeddings cùng với metadata `tenant_id`.
        """
        try:
            await self._ensure_collection_exists()
            if not chunks:
                return

            # Gắn tenant_id vào mỗi metadata và sinh deterministic UUID5 point ID (#734)
            point_ids = []
            for idx, meta in enumerate(metadatas):
                meta["tenant_id"] = tenant_id
                doc_id = meta.get("document_id") or ""
                chunk_idx = meta.get("chunk_index", idx)
                key = f"{tenant_id}:{doc_id}:{chunk_idx}"
                point_ids.append(str(uuid.uuid5(uuid.NAMESPACE_DNS, key)))

            if self._is_real_client():
                vectors = await self._dense_vectors_batch(chunks)
                using = await self._resolve_vector_name()
                points = [
                    PointStruct(
                        id=pid,
                        vector={using: vec} if using else vec,
                        payload={**metadatas[idx], "document": chunks[idx]},
                    )
                    for idx, (pid, vec) in enumerate(
                        zip(point_ids, vectors, strict=True)
                    )
                ]
                await asyncio.wait_for(
                    self.client.upsert(
                        collection_name=self.collection_name,
                        points=points,
                    ),
                    timeout=self.upsert_timeout,
                )
            else:
                await asyncio.wait_for(
                    self.client.add(
                        collection_name=self.collection_name,
                        documents=chunks,
                        metadata=metadatas,
                        ids=point_ids,
                    ),
                    timeout=self.upsert_timeout,
                )
        except Exception as e:
            logger.error("Error upserting vectors to Qdrant: %s", e)
            raise QdrantAdapterError(f"Upsert failed: {str(e)}") from e

    async def replace_tenant_vectors(
        self, tenant_id: str, chunks: list[str], metadatas: list[dict[str, Any]]
    ) -> None:
        """Xóa toàn bộ vector cũ của tenant rồi upsert lại (idempotent).

        Dùng cho RAG ingestion định kỳ: tránh tích lũy bản trùng và làm sạch
        citation cũ (VD: source_url nội bộ trước đây).
        """
        await self._ensure_collection_exists()
        try:
            tenant_filter = Filter(
                must=[
                    FieldCondition(key="tenant_id", match=MatchValue(value=tenant_id))
                ]
            )
            await self.client.delete(
                collection_name=self.collection_name,
                points_selector=tenant_filter,
            )
        except Exception as e:
            logger.warning("Không xóa được vector cũ của tenant %s: %s", tenant_id, e)
        if chunks:
            await self.upsert_vectors(tenant_id, chunks, metadatas)

    async def search(
        self,
        tenant_id: str,
        query: str,
        limit: int = 5,
        filters: dict[str, Any] | None = None,
        min_score: float | None = None,
    ) -> list[dict[str, Any]]:
        """
        Hybrid Search kết hợp Dense và BM25, filter theo tenant_id (Data Isolation)
        và lọc kết quả dưới ngưỡng RAG_MIN_SCORE.
        """
        try:
            await self._ensure_collection_exists()

            raw_min = (
                min_score
                if min_score is not None
                else getattr(settings, "RAG_MIN_SCORE", 0.35)
            )
            threshold = (
                float(raw_min)
                if isinstance(raw_min, int | float) and not isinstance(raw_min, bool)
                else 0.35
            )

            # Khởi tạo filter để chỉ search trong dữ liệu của tenant hiện tại
            must_conditions = [
                FieldCondition(key="tenant_id", match=MatchValue(value=tenant_id))
            ]

            if filters:
                for k, v in filters.items():
                    must_conditions.append(
                        FieldCondition(key=k, match=MatchValue(value=v))
                    )

            tenant_filter = Filter(must=must_conditions)

            # Hybrid (Dense+BM25) khi đủ models, ngược lại dense-only.
            if self._hybrid:
                results = await asyncio.wait_for(
                    self.client.query(
                        collection_name=self.collection_name,
                        query_text=query,
                        query_filter=tenant_filter,
                        limit=limit,
                    ),
                    timeout=self.search_timeout,
                )
                formatted_results = []
                for hit in results:
                    score = getattr(hit, "score", None)
                    if score is None or float(score) < threshold:
                        continue
                    formatted_results.append(
                        {
                            "id": hit.id,
                            "score": float(score),
                            "document": hit.document,
                            "metadata": hit.metadata,
                        }
                    )
            else:
                query_vector = await self._dense_vector(query)
                using = await self._resolve_vector_name()
                # qdrant-client 1.10: named vector truyền dạng tuple (name, vector)
                # (không có kwarg `using`). Thiếu tên → Qdrant 400
                # "Vector params for  are not specified".
                qv = (using, query_vector) if using else query_vector
                points = await asyncio.wait_for(
                    self.client.search(
                        collection_name=self.collection_name,
                        query_vector=qv,  # type: ignore[arg-type]
                        query_filter=tenant_filter,
                        limit=limit,
                        with_payload=True,
                    ),
                    timeout=self.search_timeout,
                )
                formatted_results = []
                for hit in points:
                    score = getattr(hit, "score", None)
                    if score is None or float(score) < threshold:
                        continue
                    payload = dict(hit.payload or {})
                    formatted_results.append(
                        {
                            "id": hit.id,
                            "score": float(score),
                            "document": payload.pop("document", None),
                            "metadata": payload,
                        }
                    )

            return formatted_results
        except Exception as e:
            logger.error("Error executing hybrid search in Qdrant: %s", e)
            raise QdrantAdapterError(f"Search failed: {str(e)}") from e

    async def delete_by_tenant(self, tenant_id: str) -> bool:
        """
        Xóa toàn bộ dữ liệu của một tenant khỏi vector DB.
        """
        try:
            await self._ensure_collection_exists()

            tenant_filter = Filter(
                must=[
                    FieldCondition(key="tenant_id", match=MatchValue(value=tenant_id))
                ]
            )

            await self.client.delete(
                collection_name=self.collection_name, points_selector=tenant_filter
            )
            return True
        except Exception as e:
            logger.error("Error deleting tenant data from Qdrant: %s", e)
            raise QdrantAdapterError(f"Delete failed: {str(e)}") from e
