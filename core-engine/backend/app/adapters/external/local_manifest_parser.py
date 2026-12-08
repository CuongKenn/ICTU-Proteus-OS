# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# Outbound Adapter — Local Manifest Parser

import logging
from pathlib import Path

import yaml
from pydantic import ValidationError

from app.core.domain.exceptions import ProteusBaseException
from app.core.domain.plugin_manifest import PluginManifest
from app.core.domain.ports import AbstractManifestParserPort
from app.infrastructure.config import settings

logger = logging.getLogger(__name__)


class ManifestParserError(ProteusBaseException):
    """Lỗi khi đọc hoặc parse manifest."""


def _resolve_repo_root() -> Path:
    backend_dir = Path(__file__).resolve().parent.parent.parent.parent
    return backend_dir.parent.parent


def _resolve_dir(raw_dir: str, fallback_rel: str) -> Path:
    path = Path(raw_dir)
    if path.exists():
        return path.resolve()
    root_dir = _resolve_repo_root()
    clean = str(raw_dir).lstrip("/\\")
    if clean:
        candidate = (root_dir / clean).resolve()
        if candidate.exists():
            return candidate
    return (root_dir / fallback_rel).resolve()


class LocalManifestParser(AbstractManifestParserPort):
    """
    Adapter để đọc và parse file manifest.yaml từ ổ đĩa (Local filesystem).
    Hỗ trợ song song thư mục plugin chính thức (`PLUGINS_DIR`, read-only)
    và thư mục plugin runtime sinh từ AI Plugin Studio (`RUNTIME_PLUGINS_DIR`).
    """

    def __init__(self) -> None:
        self._plugins_dir = _resolve_dir(settings.PLUGINS_DIR, "plugins")
        raw_runtime = getattr(settings, "RUNTIME_PLUGINS_DIR", "/runtime-plugins")
        if (
            str(raw_runtime).replace("\\", "/") == "/runtime-plugins"
            and not Path("/runtime-plugins").exists()
        ):
            self._runtime_plugins_dir = (
                _resolve_repo_root() / ".runtime-plugins"
            ).resolve()
        else:
            rt_path = Path(raw_runtime)
            self._runtime_plugins_dir = (
                rt_path.resolve()
                if rt_path.is_absolute()
                else (_resolve_repo_root() / raw_runtime).resolve()
            )

    @property
    def plugins_dir(self) -> Path:
        """Thư mục gốc chứa tất cả plugins chính thức."""
        return self._plugins_dir

    @property
    def runtime_plugins_dir(self) -> Path:
        """Thư mục lưu plugin khai báo xuất bản bởi Admin qua AI Plugin Studio."""
        return self._runtime_plugins_dir

    def _find_in_base(self, base: Path, plugin_code_name: str) -> Path | None:
        if not base.exists():
            return None
        base_resolved = base.resolve()
        candidates = [plugin_code_name]
        if not plugin_code_name.endswith("-module"):
            candidates.append(f"{plugin_code_name}-module")
        for candidate_name in candidates:
            candidate_dir = (base_resolved / candidate_name).resolve()
            if not candidate_dir.is_relative_to(base_resolved):
                continue
            if (candidate_dir / "manifest.yaml").exists():
                return candidate_dir
        return None

    def resolve_plugin_dir(self, plugin_code_name: str) -> Path | None:
        """Tìm thư mục plugin (ưu tiên thư mục chính thức trước để chống shadow)."""
        if (
            not plugin_code_name
            or ".." in plugin_code_name
            or "/" in plugin_code_name
            or "\\" in plugin_code_name
        ):
            return None
        official = self._find_in_base(self._plugins_dir, plugin_code_name)
        if official is not None:
            return official
        return self._find_in_base(self._runtime_plugins_dir, plugin_code_name)

    def iter_plugin_dirs(self) -> list[tuple[Path, bool]]:
        """Trả về [(plugin_dir, is_runtime)] với official ưu tiên trước."""
        seen: set[str] = set()
        results: list[tuple[Path, bool]] = []
        for base, is_runtime in (
            (self._plugins_dir, False),
            (self._runtime_plugins_dir, True),
        ):
            if not base.exists():
                continue
            for entry in sorted(base.iterdir(), key=lambda p: p.name):
                if (
                    not entry.is_dir()
                    or entry.name.startswith(("_", "."))
                    or entry.name in seen
                ):
                    continue
                if (entry / "manifest.yaml").exists():
                    seen.add(entry.name)
                    results.append((entry, is_runtime))
        return results

    def parse(self, plugin_code_name: str) -> PluginManifest:
        """
        Đọc file manifest.yaml của plugin và parse thành PluginManifest entity.
        """
        plugin_dir = self.resolve_plugin_dir(plugin_code_name)
        if plugin_dir is None:
            raise ManifestParserError(
                f"Không tìm thấy file manifest.yaml cho plugin '{plugin_code_name}'"
            )
        manifest_path = plugin_dir / "manifest.yaml"

        try:
            with open(manifest_path, encoding="utf-8-sig") as f:
                data = yaml.safe_load(f)
        except yaml.YAMLError as e:
            raise ManifestParserError(
                f"File manifest.yaml không hợp lệ (YAML Error): {e}"
            )
        except Exception as e:
            raise ManifestParserError(f"Lỗi khi đọc file manifest.yaml: {e}")

        if not data:
            raise ManifestParserError("File manifest.yaml trống.")

        try:
            manifest = PluginManifest(**data)
            return manifest
        except ValidationError as e:
            logger.error("Manifest validation error", extra={"error": e.errors()})
            raise ManifestParserError(f"Lỗi validate schema manifest.yaml: {e}")
