# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Web Push Adapter — Pure-Python RFC 8291 (aes128gcm) & RFC 8292 (VAPID)."""

from __future__ import annotations

import base64
import ipaddress
import json
import logging
import os
import struct
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

logger = logging.getLogger(__name__)

_BLOCKED_HOSTNAMES: frozenset[str] = frozenset(
    {
        "localhost",
        "localhost.localdomain",
        "metadata.google.internal",
        "metadata",
    }
)


def b64url_encode(data: bytes) -> str:
    """Encode bytes as unpadded URL-safe base64."""
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def b64url_decode(value: str) -> bytes:
    """Decode padded or unpadded URL-safe base64 string."""
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Empty base64url value.")
    padding = "=" * (-len(cleaned) % 4)
    return base64.urlsafe_b64decode((cleaned + padding).encode("ascii"))


def generate_vapid_keypair() -> tuple[str, str]:
    """Generate a P-256 VAPID keypair returning `(public_b64url, private_b64url)`."""
    private_key = ec.generate_private_key(ec.SECP256R1())
    public_bytes = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.X962,
        format=serialization.PublicFormat.UncompressedPoint,
    )
    private_bytes = private_key.private_numbers().private_value.to_bytes(32, "big")
    return b64url_encode(public_bytes), b64url_encode(private_bytes)


def validate_push_endpoint(endpoint: str, *, allow_localhost: bool = False) -> str:
    """Validate Web Push subscription endpoint URL against SSRF and invalid schemes."""
    cleaned = (endpoint or "").strip()
    if not cleaned or len(cleaned) > 2048:
        raise ValueError("Endpoint Web Push không hợp lệ hoặc vượt quá 2048 ký tự.")

    parsed = urlparse(cleaned)
    if parsed.scheme.lower() != "https":
        if not (
            allow_localhost
            and parsed.scheme.lower() == "http"
            and (parsed.hostname or "").lower() in {"localhost", "127.0.0.1"}
        ):
            raise ValueError("Endpoint Web Push bắt buộc phải dùng HTTPS.")

    if parsed.username or parsed.password:
        raise ValueError("Endpoint Web Push không được chứa thông tin xác thực.")

    hostname = (parsed.hostname or "").strip().lower()
    if not hostname:
        raise ValueError("Endpoint Web Push thiếu hostname hợp lệ.")

    if not allow_localhost:
        if hostname in _BLOCKED_HOSTNAMES or hostname.endswith(".local"):
            raise ValueError("Hostname của endpoint Web Push không được phép.")
        try:
            ip_obj = ipaddress.ip_address(hostname)
            if (
                ip_obj.is_private
                or ip_obj.is_loopback
                or ip_obj.is_link_local
                or ip_obj.is_multicast
                or ip_obj.is_reserved
                or ip_obj.is_unspecified
            ):
                raise ValueError("Không cho phép địa chỉ IP nội bộ cho Web Push.")
        except ValueError as exc:
            if "Web Push" in str(exc):
                raise

    return cleaned


def validate_subscription_keys(p256dh: str, auth: str) -> tuple[bytes, bytes]:
    """Validate and decode browser PushSubscription `p256dh` (65B) and `auth` (16B)."""
    try:
        p256dh_bytes = b64url_decode(p256dh)
    except Exception as exc:
        raise ValueError("Khóa p256dh không đúng định dạng base64url.") from exc

    if len(p256dh_bytes) != 65 or p256dh_bytes[0] != 0x04:
        raise ValueError("Khóa p256dh phải là điểm P-256 uncompressed 65 byte.")

    try:
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), p256dh_bytes)
    except Exception as exc:
        raise ValueError(
            "Khóa p256dh không phải điểm hợp lệ trên đường cong P-256."
        ) from exc

    try:
        auth_bytes = b64url_decode(auth)
    except Exception as exc:
        raise ValueError("Khóa auth không đúng định dạng base64url.") from exc

    if len(auth_bytes) != 16:
        raise ValueError("Khóa auth phải có độ dài chính xác 16 byte.")

    return p256dh_bytes, auth_bytes


def _load_vapid_private_key(vapid_private_key: str) -> ec.EllipticCurvePrivateKey:
    raw = (vapid_private_key or "").strip()
    if not raw:
        raise ValueError("Thiếu VAPID_PRIVATE_KEY.")
    if raw.startswith("-----BEGIN"):
        loaded = serialization.load_pem_private_key(raw.encode("utf-8"), password=None)
        if not isinstance(loaded, ec.EllipticCurvePrivateKey):
            raise ValueError("VAPID_PRIVATE_KEY PEM không phải khóa EC P-256.")
        return loaded

    key_bytes = b64url_decode(raw)
    if len(key_bytes) != 32:
        raise ValueError("VAPID_PRIVATE_KEY base64url phải có độ dài 32 byte.")
    private_int = int.from_bytes(key_bytes, "big")
    return ec.derive_private_key(private_int, ec.SECP256R1())


def build_vapid_authorization_header(
    endpoint: str,
    vapid_public_key: str,
    vapid_private_key: str,
    subject: str,
    *,
    ttl_seconds: int = 43200,
    now_ts: int | None = None,
) -> str:
    """Sign an RFC 8292 ES256 VAPID JWT and return `vapid t=..., k=...`."""
    parsed = urlparse(endpoint)
    if not parsed.scheme or not parsed.netloc:
        raise ValueError("Endpoint không hợp lệ để tạo VAPID audience.")
    audience = f"{parsed.scheme}://{parsed.netloc}"

    issued_at = int(now_ts if now_ts is not None else time.time())
    exp_ts = issued_at + max(60, min(int(ttl_seconds), 86400))

    header_b64 = b64url_encode(
        json.dumps({"typ": "JWT", "alg": "ES256"}, separators=(",", ":")).encode(
            "utf-8"
        )
    )
    claims_b64 = b64url_encode(
        json.dumps(
            {
                "aud": audience,
                "exp": exp_ts,
                "sub": (subject or "mailto:admin@proteus.local").strip(),
            },
            separators=(",", ":"),
        ).encode("utf-8")
    )
    signing_input = f"{header_b64}.{claims_b64}".encode("ascii")

    private_key = _load_vapid_private_key(vapid_private_key)
    der_signature = private_key.sign(signing_input, ec.ECDSA(hashes.SHA256()))
    r, s = decode_dss_signature(der_signature)
    raw_signature = r.to_bytes(32, "big") + s.to_bytes(32, "big")
    jwt_token = f"{header_b64}.{claims_b64}.{b64url_encode(raw_signature)}"
    return f"vapid t={jwt_token}, k={vapid_public_key.strip()}"


def encrypt_web_push_payload(
    payload: bytes,
    p256dh_b64url: str,
    auth_b64url: str,
    *,
    salt: bytes | None = None,
    as_private_key: ec.EllipticCurvePrivateKey | None = None,
) -> bytes:
    """Encrypt Web Push payload using RFC 8291 (`aes128gcm`) content encoding."""
    ua_pub_bytes, auth_secret = validate_subscription_keys(p256dh_b64url, auth_b64url)
    ua_pub_key = ec.EllipticCurvePublicKey.from_encoded_point(
        ec.SECP256R1(), ua_pub_bytes
    )

    ephemeral_priv = as_private_key or ec.generate_private_key(ec.SECP256R1())
    as_pub_bytes = ephemeral_priv.public_key().public_bytes(
        encoding=serialization.Encoding.X962,
        format=serialization.PublicFormat.UncompressedPoint,
    )

    shared_secret = ephemeral_priv.exchange(ec.ECDH(), ua_pub_key)
    ikm_info = b"WebPush: info\x00" + ua_pub_bytes + as_pub_bytes
    ikm = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=auth_secret,
        info=ikm_info,
    ).derive(shared_secret)

    salt_bytes = salt if salt is not None else os.urandom(16)
    if len(salt_bytes) != 16:
        raise ValueError("Salt phải có độ dài 16 byte.")

    cek = HKDF(
        algorithm=hashes.SHA256(),
        length=16,
        salt=salt_bytes,
        info=b"Content-Encoding: aes128gcm\x00",
    ).derive(ikm)
    nonce = HKDF(
        algorithm=hashes.SHA256(),
        length=12,
        salt=salt_bytes,
        info=b"Content-Encoding: nonce\x00",
    ).derive(ikm)

    # RFC 8188 record delimiter: 0x02 marks final record
    padded_plaintext = payload + b"\x02"
    ciphertext = AESGCM(cek).encrypt(nonce, padded_plaintext, None)
    header = salt_bytes + struct.pack("!IB", 4096, len(as_pub_bytes)) + as_pub_bytes
    return header + ciphertext


@dataclass(frozen=True)
class PushDeliveryResult:
    ok: bool
    status_code: int
    gone: bool = False
    retryable: bool = False
    error: str | None = None


class WebPushAdapter:
    """Async Web Push HTTP sender using RFC 8291 encryption & RFC 8292 VAPID."""

    def __init__(
        self,
        *,
        vapid_public_key: str,
        vapid_private_key: str,
        vapid_subject: str = "mailto:admin@proteus.local",
        client: httpx.AsyncClient | None = None,
        timeout_seconds: float = 8.0,
        allow_localhost: bool = False,
    ) -> None:
        self.vapid_public_key = vapid_public_key
        self.vapid_private_key = vapid_private_key
        self.vapid_subject = vapid_subject
        self._client = client
        self.timeout_seconds = timeout_seconds
        self.allow_localhost = allow_localhost

    async def send_push(
        self,
        *,
        endpoint: str,
        p256dh: str,
        auth: str,
        payload: dict[str, Any],
        ttl: int = 86400,
        urgency: str = "normal",
    ) -> PushDeliveryResult:
        try:
            safe_endpoint = validate_push_endpoint(
                endpoint, allow_localhost=self.allow_localhost
            )
            encoded_payload = json.dumps(
                payload, ensure_ascii=False, separators=(",", ":")
            ).encode("utf-8")
            body = encrypt_web_push_payload(encoded_payload, p256dh, auth)
            auth_header = build_vapid_authorization_header(
                safe_endpoint,
                self.vapid_public_key,
                self.vapid_private_key,
                self.vapid_subject,
            )
        except Exception as exc:
            return PushDeliveryResult(
                ok=False,
                status_code=0,
                gone=False,
                retryable=False,
                error=str(exc),
            )

        headers = {
            "Authorization": auth_header,
            "Content-Encoding": "aes128gcm",
            "Content-Type": "application/octet-stream",
            "TTL": str(max(0, min(int(ttl), 2419200))),
            "Urgency": (
                urgency
                if urgency in {"very-low", "low", "normal", "high"}
                else "normal"
            ),
        }

        async def _post(http_client: httpx.AsyncClient) -> PushDeliveryResult:
            try:
                resp = await http_client.post(
                    safe_endpoint,
                    content=body,
                    headers=headers,
                    timeout=self.timeout_seconds,
                )
            except httpx.HTTPError as exc:
                return PushDeliveryResult(
                    ok=False,
                    status_code=0,
                    gone=False,
                    retryable=True,
                    error=str(exc),
                )

            code = int(resp.status_code)
            if 200 <= code < 300:
                return PushDeliveryResult(ok=True, status_code=code)
            if code in (404, 410):
                return PushDeliveryResult(
                    ok=False,
                    status_code=code,
                    gone=True,
                    retryable=False,
                    error=f"Push subscription gone ({code})",
                )
            return PushDeliveryResult(
                ok=False,
                status_code=code,
                gone=False,
                retryable=code == 429 or code >= 500,
                error=f"Push service responded with HTTP {code}",
            )

        if self._client is not None:
            return await _post(self._client)

        async with httpx.AsyncClient(timeout=self.timeout_seconds) as temp_client:
            return await _post(temp_client)
