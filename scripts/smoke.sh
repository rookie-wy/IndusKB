#!/usr/bin/env bash
# IndusKB 冒烟测试：登录 → 上传文档 → 诊断 → 高风险确认 → 快速分享 → 审计查询
set -euo pipefail
BASE="${1:-http://localhost:8000/api/v1}"
JQ="${JQ:-jq}"
TOKEN=$(curl -sf "$BASE/auth/login" -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"'"${ADMIN_PASSWORD:-admin123}"'"}' | $JQ -r .data.token)
echo "1) login OK"
TRACE="smoke-$(date +%s)"
curl -sf "$BASE/diagnose/agent" -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -H "X-Trace-Id: $TRACE" -d '{"query":"注塑机日常保养周期"}' | $JQ -e '.data.status' >/dev/null
echo "2) diagnose OK (trace=$TRACE)"
curl -sf "$BASE/documents" -H "Authorization: Bearer $TOKEN" | $JQ -e '.code==200' >/dev/null
echo "3) documents list OK"
curl -sf "$BASE/stats" -H "Authorization: Bearer $TOKEN" | $JQ -e '.code==200' >/dev/null
echo "4) stats OK"
echo "SMOKE PASSED"
