# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Unit & Router tests cho PWA Web Push (RFC 8291/8292, FORCE RLS, Router & Worker)."""

from __future__ import annotations

import json
import os
import struct
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from httpx import ASGITransport, AsyncClient

from app.adapters.external.web_push_adapter import (
    WebPushAdapter,
    b64url_decode,
    b64url_encode,
    build_vapid_authorization_header,
    encrypt_web_push_payload,
    generate_vapid_keypair,
    validate_push_endpoint,
    validate_subscription_keys,
)
from app.core.domain.entities import TenantContext
from app.entrypoints.dependencies import (
    get_current_tenant_context,
    get_push_subscription_repo,
    get_push_subscription_repo_write,
)
from app.infrastructure.config import settings
from app.workers.web_push_worker import (
    WebPushDispatcherWorker,
    build_push_payload,
    should_push_notification,
)
from main import app


def _make_ua_subscription_keys() -> tuple[ec.EllipticCurvePrivateKey, str, str]:
    ua_priv = ec.generate_private_key(ec.SECP256R1())
    ua_pub_bytes = ua_priv.public_key().public_bytes(
        encoding=serialization.Encoding.X962,
        format=serialization.PublicFormat.UncompressedPoint,
    )
    auth_secret = os.urandom(16)
    return ua_priv, b64url_encode(ua_pub_bytes), b64url_encode(auth_secret)


def _decrypt_aes128gcm(
    ciphertext_blob: bytes,
    ua_priv: ec.EllipticCurvePrivateKey,
    auth_b64url: str,
) -> bytes:
    """RFC 8291 User-Agent decryption used to prove exact round-trip correctness."""
    salt = ciphertext_blob[:16]
    rs, key_id_len = struct.unpack("!IB", ciphertext_blob[16:21])
    assert rs == 4096
    as_pub_bytes = ciphertext_blob[21 : 21 + key_id_len]
    encrypted_record = ciphertext_blob[21 + key_id_len :]

    ua_pub_bytes = ua_priv.public_key().public_bytes(
        encoding=serialization.Encoding.X962,
        format=serialization.PublicFormat.UncompressedPoint,
    )
    as_pub_key = ec.EllipticCurvePublicKey.from_encoded_point(
        ec.SECP256R1(), as_pub_bytes
    )
    shared_secret = ua_priv.exchange(ec.ECDH(), as_pub_key)
    auth_secret = b64url_decode(auth_b64url)

    ikm = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=auth_secret,
        info=b"WebPush: info\x00" + ua_pub_bytes + as_pub_bytes,
    ).derive(shared_secret)
    cek = HKDF(
        algorithm=hashes.SHA256(),
        length=16,
        salt=salt,
        info=b"Content-Encoding: aes128gcm\x00",
    ).derive(ikm)
    nonce = HKDF(
        algorithm=hashes.SHA256(),
        length=12,
        salt=salt,
        info=b"Content-Encoding: nonce\x00",
    ).derive(ikm)
    padded_plaintext = AESGCM(cek).decrypt(nonce, encrypted_record, None)
    assert padded_plaintext.endswith(b"\x02")
    return padded_plaintext[:-1]


def test_vapid_keypair_and_jwt_signature_verification():
    pub_b64, priv_b64 = generate_vapid_keypair()
    pub_bytes = b64url_decode(pub_b64)
    priv_bytes = b64url_decode(priv_b64)
    assert len(pub_bytes) == 65 and pub_bytes[0] == 0x04
    assert len(priv_bytes) == 32

    header_value = build_vapid_authorization_header(
        "https://fcm.googleapis.com/fcm/send/abc123",
        pub_b64,
        priv_b64,
        "mailto:security@proteus.local",
        now_ts=1_700_000_000,
    )
    assert header_value.startswith("vapid t=")
    token_part, key_part = header_value[len("vapid t=") :].split(", k=")
    assert key_part == pub_b64

    h_b64, c_b64, sig_b64 = token_part.split(".")
    header = json.loads(b64url_decode(h_b64).decode("utf-8"))
    claims = json.loads(b64url_decode(c_b64).decode("utf-8"))
    assert header == {"typ": "JWT", "alg": "ES256"}
    assert claims["aud"] == "https://fcm.googleapis.com"
    assert claims["sub"] == "mailto:security@proteus.local"
    assert claims["exp"] == 1_700_000_000 + 43200

    raw_sig = b64url_decode(sig_b64)
    assert len(raw_sig) == 64
    r = int.from_bytes(raw_sig[:32], "big")
    s = int.from_bytes(raw_sig[32:], "big")
    der_sig = encode_dss_signature(r, s)
    pub_key = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), pub_bytes)
    pub_key.verify(
        der_sig, f"{h_b64}.{c_b64}".encode("ascii"), ec.ECDSA(hashes.SHA256())
    )


def test_rfc8291_aes128gcm_encrypt_decrypt_roundtrip_unicode():
    ua_priv, p256dh_b64, auth_b64 = _make_ua_subscription_keys()
    original = {
        "title": "Proteus OS — Duyệt lệnh AI (HITL)",
        "body": "Cảnh báo SLA 80%: Phiếu #42 sắp quá hạn xử lý.",
        "url": "/approvals",
    }
    raw_json = json.dumps(original, ensure_ascii=False).encode("utf-8")
    encrypted = encrypt_web_push_payload(raw_json, p256dh_b64, auth_b64)
    decrypted = _decrypt_aes128gcm(encrypted, ua_priv, auth_b64)
    assert json.loads(decrypted.decode("utf-8")) == original


def test_validate_push_endpoint_ssrf_and_schemes():
    assert (
        validate_push_endpoint("https://fcm.googleapis.com/fcm/send/xyz")
        == "https://fcm.googleapis.com/fcm/send/xyz"
    )
    assert (
        validate_push_endpoint("https://web.push.apple.com/QBSomeEndpoint")
        == "https://web.push.apple.com/QBSomeEndpoint"
    )

    bad_endpoints = [
        "",
        "http://fcm.googleapis.com/fcm/send/xyz",
        "https://127.0.0.1/push",
        "https://10.0.0.5/push",
        "https://169.254.169.254/latest/meta-data",
        "https://localhost/push",
        "https://service.proteus.local/push",
        "https://user:pass@fcm.googleapis.com/push",
        "https://fcm.googleapis.com/" + ("a" * 2050),
    ]
    for bad in bad_endpoints:
        with pytest.raises(ValueError):
            validate_push_endpoint(bad)


def test_validate_subscription_keys_rejects_invalid_inputs():
    _, valid_p256dh, valid_auth = _make_ua_subscription_keys()
    p_bytes, a_bytes = validate_subscription_keys(valid_p256dh, valid_auth)
    assert len(p_bytes) == 65
    assert len(a_bytes) == 16

    with pytest.raises(ValueError):
        validate_subscription_keys("not-valid-base64!!!", valid_auth)
    with pytest.raises(ValueError):
        validate_subscription_keys(b64url_encode(b"\x04" + b"\x00" * 64), valid_auth)
    with pytest.raises(ValueError):
        validate_subscription_keys(valid_p256dh, b64url_encode(b"short"))


def test_migration_enforces_force_rls_and_single_chain():
    backend_root = Path(__file__).resolve().parents[2]
    mig_path = (
        backend_root
        / "migrations"
        / "versions"
        / "u5p6q7r8s9t1_add_push_subscriptions.py"
    )
    assert mig_path.exists()
    content = mig_path.read_text(encoding="utf-8")
    assert 'revision: str = "u5p6q7r8s9t1"' in content
    assert 'down_revision: str | None = "t4o5p6q7r8s0"' in content
    assert "ALTER TABLE push_subscriptions ENABLE ROW LEVEL SECURITY;" in content
    assert "ALTER TABLE push_subscriptions FORCE ROW LEVEL SECURITY;" in content
    assert "tenant_isolation_policy_push_subscriptions" in content
    assert "NULLIF(current_setting('app.current_tenant_id', true), '')::uuid" in content
    assert "__system__" in content


@pytest.mark.asyncio
async def test_web_push_adapter_handles_201_and_410_gone():
    pub_b64, priv_b64 = generate_vapid_keypair()
    _, p256dh_b64, auth_b64 = _make_ua_subscription_keys()

    def _ok_handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Content-Encoding"] == "aes128gcm"
        assert request.headers["Authorization"].startswith("vapid t=")
        return httpx.Response(201)

    ok_client = httpx.AsyncClient(transport=httpx.MockTransport(_ok_handler))
    adapter = WebPushAdapter(
        vapid_public_key=pub_b64,
        vapid_private_key=priv_b64,
        client=ok_client,
    )
    ok_res = await adapter.send_push(
        endpoint="https://fcm.googleapis.com/fcm/send/token-1",
        p256dh=p256dh_b64,
        auth=auth_b64,
        payload={"title": "Test", "body": "OK", "url": "/approvals"},
    )
    await ok_client.aclose()
    assert ok_res.ok is True
    assert ok_res.status_code == 201
    assert ok_res.gone is False

    gone_client = httpx.AsyncClient(
        transport=httpx.MockTransport(lambda req: httpx.Response(410))
    )
    gone_adapter = WebPushAdapter(
        vapid_public_key=pub_b64,
        vapid_private_key=priv_b64,
        client=gone_client,
    )
    gone_res = await gone_adapter.send_push(
        endpoint="https://fcm.googleapis.com/fcm/send/token-expired",
        p256dh=p256dh_b64,
        auth=auth_b64,
        payload={"title": "Test", "body": "Expired", "url": "/approvals"},
    )
    await gone_client.aclose()
    assert gone_res.ok is False
    assert gone_res.status_code == 410
    assert gone_res.gone is True


@pytest.mark.asyncio
async def test_web_push_router_config_subscribe_list_unsubscribe_and_test():
    pub_b64, priv_b64 = generate_vapid_keypair()
    _, p256dh_b64, auth_b64 = _make_ua_subscription_keys()
    tenant_id = uuid.uuid4()
    user_id = uuid.uuid4()
    sub_id = uuid.uuid4()

    ctx = TenantContext(
        tenant_id=tenant_id,
        user_id=user_id,
        roles=["tenant_admin"],
        full_name="Admin",
        email="admin@ictu.edu.vn",
    )

    mock_repo = AsyncMock()
    mock_repo.list_for_user.return_value = [
        {
            "id": str(sub_id),
            "tenant_id": str(tenant_id),
            "user_id": str(user_id),
            "endpoint_host": "fcm.googleapis.com",
            "endpoint_preview": "https://fcm.googleapis.com/…token-1",
            "device_label": "Chrome · Windows",
            "user_agent": "Mozilla/5.0",
            "is_active": True,
            "failure_count": 0,
            "last_pushed_at": None,
            "created_at": "2026-12-10T01:00:00+00:00",
            "updated_at": "2026-12-10T01:00:00+00:00",
        }
    ]
    mock_repo.upsert_subscription.return_value = mock_repo.list_for_user.return_value[0]
    mock_repo.delete_subscription_by_id.return_value = True
    mock_repo.list_active_models_for_user.return_value = [
        SimpleNamespace(
            id=sub_id,
            endpoint="https://fcm.googleapis.com/fcm/send/token-1",
            p256dh=p256dh_b64,
            auth=auth_b64,
        )
    ]

    app.dependency_overrides[get_current_tenant_context] = lambda: ctx
    app.dependency_overrides[get_push_subscription_repo] = lambda: mock_repo
    app.dependency_overrides[get_push_subscription_repo_write] = lambda: mock_repo

    try:
        with (
            patch.object(settings, "WEB_PUSH_ENABLED", True),
            patch.object(settings, "VAPID_PUBLIC_KEY", pub_b64),
            patch.object(settings, "VAPID_PRIVATE_KEY", priv_b64),
        ):
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://testserver"
            ) as client:
                cfg_res = await client.get("/api/v1/notifications/push/config")
                assert cfg_res.status_code == 200
                assert cfg_res.json() == {
                    "enabled": True,
                    "configured": True,
                    "vapid_public_key": pub_b64,
                }

                bad_sub = await client.post(
                    "/api/v1/notifications/push/subscribe",
                    json={
                        "endpoint": "https://127.0.0.1/evil",
                        "keys": {"p256dh": p256dh_b64, "auth": auth_b64},
                    },
                )
                assert bad_sub.status_code == 422

                ok_sub = await client.post(
                    "/api/v1/notifications/push/subscribe",
                    json={
                        "endpoint": "https://fcm.googleapis.com/fcm/send/token-1",
                        "keys": {"p256dh": p256dh_b64, "auth": auth_b64},
                        "device_label": "Chrome · Windows",
                    },
                )
                assert ok_sub.status_code == 201
                sub_payload = ok_sub.json()["subscription"]
                assert "p256dh" not in sub_payload
                assert "auth" not in sub_payload

                list_res = await client.get("/api/v1/notifications/push/subscriptions")
                assert list_res.status_code == 200
                assert list_res.json()["total"] == 1

                with patch(
                    "app.entrypoints.routers.web_push.WebPushAdapter.send_push",
                    new=AsyncMock(
                        return_value=SimpleNamespace(
                            ok=True, status_code=201, gone=False
                        )
                    ),
                ):
                    test_res = await client.post("/api/v1/notifications/push/test")
                assert test_res.status_code == 200
                assert test_res.json() == {"sent": 1, "failed": 0, "gone": 0}
                mock_repo.mark_delivered.assert_awaited_once_with(sub_id)

                unsub_res = await client.post(
                    "/api/v1/notifications/push/unsubscribe",
                    json={"subscription_id": str(sub_id)},
                )
                assert unsub_res.status_code == 200
                assert unsub_res.json() == {"removed": True}

        with (
            patch.object(settings, "WEB_PUSH_ENABLED", True),
            patch.object(settings, "VAPID_PUBLIC_KEY", ""),
            patch.object(settings, "VAPID_PRIVATE_KEY", ""),
        ):
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://testserver"
            ) as client:
                unconfigured_test = await client.post("/api/v1/notifications/push/test")
                assert unconfigured_test.status_code == 503
    finally:
        app.dependency_overrides.clear()


def test_build_push_payload_routing_and_sanitization():
    ai_payload = build_push_payload(
        {
            "id": "n1",
            "category": "AI_APPROVAL",
            "severity": "warning",
            "title": "Yêu cầu duyệt AI",
            "message": "Cần duyệt tạo PO #88",
            "dedup_key": "ai_cmd:88",
        }
    )
    assert ai_payload["url"] == "/approvals"
    assert ai_payload["requireInteraction"] is True

    sla_payload = build_push_payload(
        {
            "id": "n2",
            "category": "SLA_BREACH",
            "severity": "critical",
            "title": "Quá hạn SLA",
            "message": "Ticket #10 quá hạn",
            "action_payload": {"href": "https://evil.example/phish"},
        }
    )
    assert sla_payload["url"] == "/approvals"
    assert sla_payload["requireInteraction"] is True

    chat_payload = build_push_payload(
        {
            "id": "n3",
            "category": "CHAT_MENTION",
            "severity": "info",
            "title": "Nhắc tên trong Mattermost",
            "message": "@admin kiểm tra giúp",
            "action_payload": {"href": "/chat?channel=hr"},
        }
    )
    assert chat_payload["url"] == "/chat?channel=hr"
    assert chat_payload["requireInteraction"] is False

    assert (
        should_push_notification({"is_read": True, "action_status": "PENDING"}) is False
    )
    assert (
        should_push_notification({"is_read": False, "action_status": "APPROVED"})
        is False
    )
    assert (
        should_push_notification({"is_read": False, "action_status": "PENDING"}) is True
    )


@pytest.mark.asyncio
async def test_web_push_worker_enforces_4_eyes_and_deactivates_gone():
    tenant_id = uuid.uuid4()
    issuer_uid = uuid.uuid4()
    approver_uid = uuid.uuid4()
    sub_issuer_id = uuid.uuid4()
    sub_approver_id = uuid.uuid4()

    mock_session = AsyncMock()
    mock_session.execute = AsyncMock()
    mock_session.commit = AsyncMock()

    @asynccontextmanager
    async def _fake_session_factory():
        yield mock_session

    mock_push_repo = MagicMock()
    mock_push_repo.list_active_for_tenant = AsyncMock(
        return_value=[
            SimpleNamespace(
                id=sub_issuer_id,
                user_id=issuer_uid,
                endpoint="https://fcm.googleapis.com/fcm/send/issuer",
                p256dh="p1",
                auth="a1",
            ),
            SimpleNamespace(
                id=sub_approver_id,
                user_id=approver_uid,
                endpoint="https://fcm.googleapis.com/fcm/send/approver",
                p256dh="p2",
                auth="a2",
            ),
        ]
    )
    mock_push_repo.mark_delivered = AsyncMock()
    mock_push_repo.mark_failed = AsyncMock()

    mock_notif_repo = MagicMock()

    async def _resolve_vis(tid, uid, roles):
        _ = (tid, roles)
        return [uid], ["tenant_admin"]

    async def _resolve_email(tid, uid):
        _ = tid
        return "issuer@ictu.edu.vn" if uid == issuer_uid else "approver@ictu.edu.vn"

    mock_notif_repo._resolve_visibility_context = AsyncMock(side_effect=_resolve_vis)
    mock_notif_repo._resolve_user_email = AsyncMock(side_effect=_resolve_email)

    mock_adapter = MagicMock()
    mock_adapter.send_push = AsyncMock(
        return_value=SimpleNamespace(ok=False, status_code=410, gone=True)
    )

    worker = WebPushDispatcherWorker(
        session_factory=_fake_session_factory,
        adapter=mock_adapter,
    )

    notification = {
        "id": str(uuid.uuid4()),
        "tenant_id": str(tenant_id),
        "user_id": None,
        "target_role": "tenant_admin",
        "category": "AI_APPROVAL",
        "severity": "warning",
        "title": "Duyệt lệnh AI",
        "message": "Yêu cầu duyệt tạo bản ghi",
        "action_type": "ai_command_approval",
        "action_status": "PENDING",
        "action_payload": {
            "issued_by_user_id": str(issuer_uid),
            "issued_by_email": "issuer@ictu.edu.vn",
        },
        "is_read": False,
    }

    with (
        patch(
            "app.workers.web_push_worker.set_session_tenant",
            new=AsyncMock(),
        ),
        patch(
            "app.workers.web_push_worker.SQLAlchemyPushSubscriptionRepository",
            return_value=mock_push_repo,
        ),
        patch(
            "app.workers.web_push_worker.SQLAlchemyNotificationRepository",
            return_value=mock_notif_repo,
        ),
    ):
        stats = await worker.dispatch_notification(tenant_id, notification)

    assert stats == {"sent": 0, "failed": 1, "gone": 1, "skipped": 0}
    mock_adapter.send_push.assert_awaited_once()
    assert (
        mock_adapter.send_push.call_args.kwargs["endpoint"]
        == "https://fcm.googleapis.com/fcm/send/approver"
    )
    mock_push_repo.mark_failed.assert_awaited_once_with(sub_approver_id, gone=True)
