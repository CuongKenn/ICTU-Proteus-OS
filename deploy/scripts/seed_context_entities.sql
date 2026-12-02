-- Copyright (c) 2026 CuongKenn & ICTU Team
-- SPDX-License-Identifier: AGPL-3.0-or-later
--
-- Script nạp thực thể NGSI-LD thật vào bảng `context.entity_state` (Issue #925).
-- Cách chạy:
--   psql "$DATABASE_URL" -v tenant_id="'<TENANT_UUID>'" -f deploy/scripts/seed_context_entities.sql
-- Hoặc chạy trực tiếp (tự lấy tenant active đầu tiên trong bảng `tenants`):
--   psql "$DATABASE_URL" -f deploy/scripts/seed_context_entities.sql

DO $$
DECLARE
    target_tenant UUID;
    prev_tenant TEXT;
BEGIN
    SELECT id INTO target_tenant
    FROM tenants
    WHERE deleted_at IS NULL AND is_active = TRUE
    ORDER BY created_at ASC
    LIMIT 1;

    IF target_tenant IS NULL THEN
        RAISE EXCEPTION 'Không tìm thấy tenant active nào trong bảng tenants.';
    END IF;

    prev_tenant := current_setting('app.current_tenant_id', true);
    PERFORM set_config('app.current_tenant_id', target_tenant::text, true);

    INSERT INTO context.entity_state (tenant_id, entity_id, type, payload, location, updated_at)
    VALUES
        (
            target_tenant,
            format('urn:ngsi-ld:Building:%s:c1', target_tenant),
            'Building',
            jsonb_build_object(
                'id', format('urn:ngsi-ld:Building:%s:c1', target_tenant),
                'type', 'Building',
                'name', jsonb_build_object('type', 'Property', 'value', 'Tòa nhà Điều hành C1'),
                'buildingCode', jsonb_build_object('type', 'Property', 'value', 'ICTU-C1'),
                'status', jsonb_build_object('type', 'Property', 'value', 'ACTIVE'),
                'location', jsonb_build_object('type', 'GeoProperty', 'value', jsonb_build_object('type', 'Point', 'coordinates', jsonb_build_array(105.8064, 21.5850))),
                '@context', jsonb_build_array('https://uri.etsi.org/ngsi-ld/v1.6/ngsi-ld-core-context-v1.6.jsonld')
            ),
            ST_SetSRID(ST_MakePoint(105.8064, 21.5850), 4326)::geography,
            clock_timestamp()
        ),
        (
            target_tenant,
            format('urn:ngsi-ld:Room:%s:c1-202', target_tenant),
            'Room',
            jsonb_build_object(
                'id', format('urn:ngsi-ld:Room:%s:c1-202', target_tenant),
                'type', 'Room',
                'name', jsonb_build_object('type', 'Property', 'value', 'Phòng họp Thông minh C1-202'),
                'roomCode', jsonb_build_object('type', 'Property', 'value', 'C1-202'),
                'status', jsonb_build_object('type', 'Property', 'value', 'IN_USE'),
                'belongsToBuilding', jsonb_build_object('type', 'Relationship', 'object', format('urn:ngsi-ld:Building:%s:c1', target_tenant)),
                'location', jsonb_build_object('type', 'GeoProperty', 'value', jsonb_build_object('type', 'Point', 'coordinates', jsonb_build_array(105.8065, 21.5851))),
                '@context', jsonb_build_array('https://uri.etsi.org/ngsi-ld/v1.6/ngsi-ld-core-context-v1.6.jsonld')
            ),
            ST_SetSRID(ST_MakePoint(105.8065, 21.5851), 4326)::geography,
            clock_timestamp()
        ),
        (
            target_tenant,
            format('urn:ngsi-ld:Asset:%s:srv-gpu-01', target_tenant),
            'Asset',
            jsonb_build_object(
                'id', format('urn:ngsi-ld:Asset:%s:srv-gpu-01', target_tenant),
                'type', 'Asset',
                'name', jsonb_build_object('type', 'Property', 'value', 'Cụm máy chủ GPU C6-301'),
                'assetCode', jsonb_build_object('type', 'Property', 'value', 'ICTU-GPU-01'),
                'status', jsonb_build_object('type', 'Property', 'value', 'ACTIVE'),
                'locatedIn', jsonb_build_object('type', 'Relationship', 'object', format('urn:ngsi-ld:Room:%s:c1-202', target_tenant)),
                'location', jsonb_build_object('type', 'GeoProperty', 'value', jsonb_build_object('type', 'Point', 'coordinates', jsonb_build_array(105.8058, 21.5847))),
                '@context', jsonb_build_array('https://uri.etsi.org/ngsi-ld/v1.6/ngsi-ld-core-context-v1.6.jsonld')
            ),
            ST_SetSRID(ST_MakePoint(105.8058, 21.5847), 4326)::geography,
            clock_timestamp()
        )
    ON CONFLICT (tenant_id, entity_id) DO UPDATE
    SET type = EXCLUDED.type,
        payload = EXCLUDED.payload,
        location = EXCLUDED.location,
        updated_at = clock_timestamp();

    PERFORM set_config('app.current_tenant_id', COALESCE(prev_tenant, ''), true);
    RAISE NOTICE 'Đã nạp 3 thực thể NGSI-LD vào context.entity_state cho tenant %', target_tenant;
END $$;
