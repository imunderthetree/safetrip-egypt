#!/usr/bin/env bash
# ============================================================================
# SafeTrip Egypt — Task 7: Huawei Cloud Provisioning Script (hcloud CLI)
# Provisions OBS bucket, RDS (PostgreSQL), DCS (Redis), and APIG Group.
# All credentials, region, VPC/subnet, and instance sizes come from env vars.
# ============================================================================
set -euo pipefail

: "${HUAWEI_REGION:?Set HUAWEI_REGION (e.g. af-north-1)}"
: "${HUAWEI_PROJECT_ID:?Set HUAWEI_PROJECT_ID}"
: "${VPC_ID:?Set VPC_ID}"
: "${SUBNET_ID:?Set SUBNET_ID}"
: "${SECURITY_GROUP_ID:?Set SECURITY_GROUP_ID}"
: "${RDS_PASSWORD:?Set RDS_PASSWORD}"
: "${REDIS_PASSWORD:?Set REDIS_PASSWORD}"

OBS_BUCKET="${OBS_BUCKET:-safetrip-raw-posts-${HUAWEI_PROJECT_ID:0:8}}"
RDS_FLAVOR="${RDS_FLAVOR:-rds.pg.n1.medium.2}"       # Placeholder dev size; verify in target region
REDIS_SPEC="${REDIS_SPEC:-redis.ha.xu1.tiny.r2.256}" # Placeholder dev size; verify in target region
AZ_CODE="${AZ_CODE:-${HUAWEI_REGION}a}"

echo "[1/4] Creating OBS bucket: ${OBS_BUCKET}"
hcloud OBS CreateBucket \
  --cli-region="${HUAWEI_REGION}" \
  --Bucket="${OBS_BUCKET}" \
  --x-obs-acl=private

echo "[2/4] Creating RDS for PostgreSQL instance..."
hcloud RDS CreateInstance \
  --cli-region="${HUAWEI_REGION}" \
  --project_id="${HUAWEI_PROJECT_ID}" \
  --name="safetrip-rds-pg" \
  --datastore.type="PostgreSQL" \
  --datastore.version="14" \
  --flavor_ref="${RDS_FLAVOR}" \
  --volume.type="CLOUDSSD" \
  --volume.size=40 \
  --region="${HUAWEI_REGION}" \
  --availability_zone="${AZ_CODE}" \
  --vpc_id="${VPC_ID}" \
  --subnet_id="${SUBNET_ID}" \
  --security_group_id="${SECURITY_GROUP_ID}" \
  --password="${RDS_PASSWORD}"

echo "[3/4] Creating DCS for Redis instance..."
hcloud DCS CreateInstance \
  --cli-region="${HUAWEI_REGION}" \
  --project_id="${HUAWEI_PROJECT_ID}" \
  --name="safetrip-dcs-redis" \
  --engine="Redis" \
  --engine_version="6.0" \
  --capacity=0.25 \
  --spec_code="${REDIS_SPEC}" \
  --vpc_id="${VPC_ID}" \
  --subnet_id="${SUBNET_ID}" \
  --security_group_id="${SECURITY_GROUP_ID}" \
  --password="${REDIS_PASSWORD}" \
  --az_codes.1="${AZ_CODE}"

echo "[4/4] Creating API Gateway (APIG) group..."
APIG_INSTANCE_ID="${APIG_INSTANCE_ID:?Set APIG_INSTANCE_ID (dedicated APIG gateway ID)}"
hcloud APIG CreateApiGroupV2 \
  --cli-region="${HUAWEI_REGION}" \
  --project_id="${HUAWEI_PROJECT_ID}" \
  --instance_id="${APIG_INSTANCE_ID}" \
  --name="safetrip-public-api" \
  --remark="SafeTrip Egypt public mobile API"

echo "Provisioning requests submitted. Verify instance status in Huawei Cloud Console."
