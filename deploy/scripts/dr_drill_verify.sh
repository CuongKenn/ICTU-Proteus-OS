#!/bin/bash
set -euo pipefail

# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# DR Drill Verification Script — Tự động kiểm diễn phục hồi PostgreSQL từ bản backup mới nhất,
# kiểm tra toàn vẹn gzip + SHA-256 + sự tồn tại của các bảng lõi và RLS/FORCE RLS, đo RPO/RTO
# và xuất báo cáo JSON (không đụng DB production).

BACKUP_FILE=""
BACKUP_DIR="${BACKUP_DIR:-./backups/postgres}"
REPORT_DIR="${REPORT_DIR:-./backups/dr-reports}"
POSTGRES_HOST="${POSTGRES_HOST:-localhost}"
POSTGRES_PORT="${POSTGRES_PORT:-5432}"
POSTGRES_USER="${POSTGRES_USER:-proteus}"
POSTGRES_DB="${POSTGRES_DB:-postgres}"
DRY_RUN=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --backup-file)
      BACKUP_FILE="${2:-}"
      shift 2
      ;;
    --backup-dir)
      BACKUP_DIR="${2:-}"
      shift 2
      ;;
    --report-dir)
      REPORT_DIR="${2:-}"
      shift 2
      ;;
    --postgres-host)
      POSTGRES_HOST="${2:-}"
      shift 2
      ;;
    --postgres-port)
      POSTGRES_PORT="${2:-}"
      shift 2
      ;;
    --postgres-user)
      POSTGRES_USER="${2:-}"
      shift 2
      ;;
    --postgres-db)
      POSTGRES_DB="${2:-}"
      shift 2
      ;;
    --dry-run)
      DRY_RUN=1
      shift
      ;;
    *)
      echo "Unknown option: $1" >&2
      exit 1
      ;;
  esac
done

if [[ -z "${BACKUP_FILE}" ]]; then
  if [[ -d "${BACKUP_DIR}" ]]; then
    BACKUP_FILE=$(find "${BACKUP_DIR}" -maxdepth 2 -type f -name "proteus_backup_*.sql.gz" | sort -r | head -n 1 || true)
  fi
fi

if [[ -z "${BACKUP_FILE}" || ! -f "${BACKUP_FILE}" ]]; then
  echo "Không tìm thấy file backup (.sql.gz) hợp lệ." >&2
  exit 1
fi

mkdir -p "${REPORT_DIR}"

# Kiểm tra toàn vẹn file nén gzip và tính SHA-256
gzip -t "${BACKUP_FILE}"
if command -v sha256sum >/dev/null 2>&1; then
  BACKUP_SHA256=$(sha256sum "${BACKUP_FILE}" | awk '{print $1}')
elif command -v shasum >/dev/null 2>&1; then
  BACKUP_SHA256=$(shasum -a 256 "${BACKUP_FILE}" | awk '{print $1}')
else
  BACKUP_SHA256=$(openssl dgst -sha256 "${BACKUP_FILE}" | awk '{print $NF}')
fi

NOW_EPOCH=$(date +%s)
if stat --version >/dev/null 2>&1; then
  FILE_EPOCH=$(stat -c %Y "${BACKUP_FILE}")
else
  FILE_EPOCH=$(stat -f %m "${BACKUP_FILE}")
fi
RPO_MINUTES=$(( (NOW_EPOCH - FILE_EPOCH) / 60 ))

TIMESTAMP=$(date -u +"%Y%m%d_%H%M%S")
REPORT_FILE="${REPORT_DIR}/dr_drill_report_${TIMESTAMP}.json"
TEMP_DB="proteus_dr_drill_${TIMESTAMP}"
VERIFIED_CORE_TABLES=0
RLS_ENFORCED_TABLES=0
DRILL_STATUS="DRY_RUN_PASS"

cleanup() {
  if [[ "${DRY_RUN}" -eq 0 ]]; then
    psql -h "${POSTGRES_HOST}" -p "${POSTGRES_PORT}" -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" \
      -v ON_ERROR_STOP=0 -c "DROP DATABASE IF EXISTS \"${TEMP_DB}\" WITH (FORCE);" >/dev/null 2>&1 || true
  fi
}
trap cleanup EXIT

START_EPOCH=$(date +%s)

if [[ "${DRY_RUN}" -eq 0 ]]; then
  export PGPASSWORD="${POSTGRES_PASSWORD:-}"
  psql -h "${POSTGRES_HOST}" -p "${POSTGRES_PORT}" -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" \
    -v ON_ERROR_STOP=1 -c "CREATE DATABASE \"${TEMP_DB}\";"
  gunzip -c "${BACKUP_FILE}" | psql -h "${POSTGRES_HOST}" -p "${POSTGRES_PORT}" -U "${POSTGRES_USER}" -d "${TEMP_DB}" -v ON_ERROR_STOP=1 >/dev/null

  VERIFIED_CORE_TABLES=$(psql -h "${POSTGRES_HOST}" -p "${POSTGRES_PORT}" -U "${POSTGRES_USER}" -d "${TEMP_DB}" -tAc \
    "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = 'public' AND table_name IN ('tenants','users','audit_logs','data_consents','dsar_requests','data_snapshots');" | tr -d '[:space:]')
  RLS_ENFORCED_TABLES=$(psql -h "${POSTGRES_HOST}" -p "${POSTGRES_PORT}" -U "${POSTGRES_USER}" -d "${TEMP_DB}" -tAc \
    "SELECT COUNT(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname IN ('public','context') AND c.relkind = 'r' AND c.relrowsecurity = true AND c.relforcerowsecurity = true;" | tr -d '[:space:]')

  if [[ "${VERIFIED_CORE_TABLES:-0}" -lt 6 ]]; then
    echo "DR Drill thất bại: chỉ tìm thấy ${VERIFIED_CORE_TABLES}/6 bảng lõi." >&2
    exit 1
  fi
  if [[ "${RLS_ENFORCED_TABLES:-0}" -lt 1 ]]; then
    echo "DR Drill thất bại: không phát hiện bảng bật FORCE ROW LEVEL SECURITY." >&2
    exit 1
  fi
  DRILL_STATUS="PASS"
fi

END_EPOCH=$(date +%s)
RTO_SECONDS=$(( END_EPOCH - START_EPOCH ))
EXECUTED_AT=$(date -u +"%Y-%m-%dT%H:%M:%SZ")

cat > "${REPORT_FILE}" <<EOF
{
  "status": "${DRILL_STATUS}",
  "backup_file": "${BACKUP_FILE}",
  "backup_sha256": "${BACKUP_SHA256}",
  "temp_database": "${TEMP_DB}",
  "rpo_minutes": ${RPO_MINUTES},
  "rto_seconds": ${RTO_SECONDS},
  "verified_core_tables": ${VERIFIED_CORE_TABLES:-0},
  "rls_enforced_tables": ${RLS_ENFORCED_TABLES:-0},
  "executed_at": "${EXECUTED_AT}"
}
EOF

echo "DR Drill completed (${DRILL_STATUS}). Report: ${REPORT_FILE}"
