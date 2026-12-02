# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Domain definitions for Nghị định 13/2023 Personal Data Protection Compliance."""

from __future__ import annotations

from enum import Enum
from typing import Any


class DataClassification(str, Enum):
    """4 mức phân loại bảo mật dữ liệu theo Chương 10.3 DX-OS."""

    PUBLIC = "PUBLIC"
    INTERNAL = "INTERNAL"
    CONFIDENTIAL = "CONFIDENTIAL"
    SECRET = "SECRET"


class ConsentStatus(str, Enum):
    GRANTED = "GRANTED"
    WITHDRAWN = "WITHDRAWN"


class DSARRequestType(str, Enum):
    ANONYMIZE = "ANONYMIZE"
    DELETE = "DELETE"
    EXPORT = "EXPORT"


DATA_CLASSIFICATION_POLICIES: tuple[dict[str, Any], ...] = (
    {
        "code": DataClassification.PUBLIC.value,
        "level": 1,
        "name_vi": "Công khai (Public)",
        "description_vi": "Thông tin công bố rộng rãi, biểu mẫu tiếp nhận công khai, tài liệu marketing.",
        "access_control": "Truy cập công khai hoặc không giới hạn theo tenant.",
        "encryption": "TLS khi truyền tải.",
        "examples": ["Public Intake Portal", "Danh mục hỗ trợ", "Tài liệu hướng dẫn"],
    },
    {
        "code": DataClassification.INTERNAL.value,
        "level": 2,
        "name_vi": "Nội bộ (Internal)",
        "description_vi": "Dữ liệu vận hành hàng ngày trong tổ chức, không công khai ra ngoài.",
        "access_control": "Bắt buộc đăng nhập SSO + RBAC theo tenant.",
        "encryption": "TLS + PostgreSQL Schema / RLS isolation.",
        "examples": ["Ticket nội bộ", "Đề xuất mua hàng", "Tài liệu P.A.R.A nội bộ"],
    },
    {
        "code": DataClassification.CONFIDENTIAL.value,
        "level": 3,
        "name_vi": "Mật / Dữ liệu cá nhân cơ bản (Confidential)",
        "description_vi": "Họ tên, email, SĐT, hồ sơ nhân sự & khách hàng theo NĐ 13/2023.",
        "access_control": "RBAC chặt + ghi Audit Log mọi thao tác đọc/xuất.",
        "encryption": "TLS + Mã hóa lưu trữ + Masking khi đưa qua LLM/NGSI-LD.",
        "examples": ["Hồ sơ nhân viên HR", "Danh bạ CRM", "Nhật ký đồng ý Consent"],
    },
    {
        "code": DataClassification.SECRET.value,
        "level": 4,
        "name_vi": "Tuyệt mật / Dữ liệu nhạy cảm (Secret)",
        "description_vi": "Dữ liệu tài chính, lương thưởng, chứng từ, thông tin xác thực & khóa bí mật.",
        "access_control": "Bắt buộc 2FA (TOTP), phê duyệt kép (Z3 / Human Gatekeeper) & Audit bất biến.",
        "encryption": "TLS + AES-256 / Hash một chiều SHA-256 + Không đồng bộ ra NGSI-LD.",
        "examples": [
            "Bảng lương HR",
            "Chứng từ thanh toán Finance",
            "Bí mật cấu hình & 2FA",
        ],
    },
)
