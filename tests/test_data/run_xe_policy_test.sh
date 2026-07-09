#!/usr/bin/env bash
# ==============================================================
# Chạy test policy filter cho Field "Xe"
# Usage: bash tests/test_data/run_xe_policy_test.sh <FIELD_ID>
# ==============================================================

set -e

FIELD_ID=${1:?""Thiếu FIELD_ID. Dùng: bash run_xe_policy_test.sh <field_id>""}

echo "======================================================"
echo "  XE POLICY FILTER TEST — field_id=$FIELD_ID"
echo "======================================================"

# ── BƯỚC 1: Insert test articles ──────────────────────────────
echo ""
echo "▶ BƯỚC 1: Insert test articles..."
sed "s/:FIELD_ID/$FIELD_ID/g" tests/test_data/xe_policy_test_articles.sql \
  | docker exec -i liveinfo-postgres psql -U postgres -d liveinfo -q
echo "✓ Đã insert test articles"

# ── BƯỚC 2: Kích hoạt pipeline process ───────────────────────
echo ""
echo "▶ BƯỚC 2: Kích hoạt pipeline process (package_id=$FIELD_ID)..."
docker exec liveinfo-app python3 -c "
import asyncio, os, sys
sys.path.insert(0, '/app')
os.environ.setdefault('DATABASE_URL', os.environ.get('DATABASE_URL', ''))
from src.processors.tasks import process_package
result = process_package.apply(args=[$FIELD_ID])
print('Task result:', result.get(timeout=120))
"
echo "✓ Pipeline hoàn thành"

# ── BƯỚC 3: Đọc kết quả ──────────────────────────────────────
echo ""
echo "▶ BƯỚC 3: Kết quả từ DB..."
docker exec liveinfo-postgres psql -U postgres -d liveinfo -c "
SELECT
  ra.url,
  LEFT(ra.title, 55) || '...' AS title,
  pa.status,
  pa.reject_reason
FROM processed_articles pa
JOIN raw_articles ra ON pa.raw_article_id = ra.id
WHERE ra.url LIKE 'https://test.local/xe/%'
ORDER BY ra.url;
"

# ── BƯỚC 4: So sánh với kỳ vọng ──────────────────────────────
echo ""
echo "▶ BƯỚC 4: Đối chiếu kỳ vọng..."
docker exec liveinfo-postgres psql -U postgres -d liveinfo -t -c "
SELECT
  CASE
    WHEN ra.url LIKE '%/a%' AND pa.status = 'pending_review' THEN '✅ PASS đúng kỳ vọng'
    WHEN ra.url LIKE '%/a%' AND pa.status != 'pending_review' THEN '❌ FAIL — kỳ vọng pending_review nhưng ' || pa.status
    WHEN ra.url LIKE '%/b%' AND pa.status = 'rejected'       THEN '✅ BLOCK đúng kỳ vọng'
    WHEN ra.url LIKE '%/b%' AND pa.status != 'rejected'      THEN '❌ FAIL — kỳ vọng rejected nhưng ' || pa.status
    WHEN ra.url LIKE '%/c%' AND pa.status = 'rejected'       THEN '✅ BLOCK đúng kỳ vọng'
    WHEN ra.url LIKE '%/c%' AND pa.status != 'rejected'      THEN '❌ FAIL — kỳ vọng rejected nhưng ' || pa.status
    WHEN ra.url LIKE '%/d%' AND pa.status = 'rejected'       THEN '✅ BLOCK đúng kỳ vọng'
    WHEN ra.url LIKE '%/d%' AND pa.status != 'rejected'      THEN '❌ FAIL — kỳ vọng rejected nhưng ' || pa.status
    WHEN ra.url LIKE '%/e1%' AND pa.status = 'pending_review' THEN '⚠️  SOFT_WARN đúng (vào review để biên tập viên xét)'
    WHEN ra.url LIKE '%/e2%' AND pa.status = 'pending_review' THEN '✅ PASS đúng kỳ vọng (tai nạn có phân tích)'
    ELSE '? Không xác định: ' || pa.status
  END AS ket_qua,
  LEFT(ra.url, 50) AS url_short
FROM processed_articles pa
JOIN raw_articles ra ON pa.raw_article_id = ra.id
WHERE ra.url LIKE 'https://test.local/xe/%'
ORDER BY ra.url;
"

echo ""
echo "======================================================"
echo "  TEST HOÀN THÀNH"
echo "======================================================"
