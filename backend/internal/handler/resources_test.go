package handler

import (
	"encoding/json"
	"testing"
	"time"

	"github.com/induskb/backend/internal/domain"
)

// 回归：parts_used 写入端是 JSON 数组，读取端必须还原为数组。
// 修复前恒返回 {"raw": "<json 字符串>"}，导致 API 契约与实际形状不一致，
// 前端被迫用联合类型 {raw?: string} | string 兜底。
func TestFaultRecordPartsUsedIsJSONArray(t *testing.T) {
	rec := &domain.FaultRecord{
		ID: "f1", FaultCode: "E-107", Symptoms: "水流量不足",
		PartsUsed: `[{"code":"AH850-CW02","name":"冷却水泵"}]`,
		CreatedAt: time.Now().UTC(),
	}
	item := faultRecordToItem(rec)

	raw, err := json.Marshal(item["parts_used"])
	if err != nil {
		t.Fatalf("序列化 parts_used 失败: %v", err)
	}
	if string(raw) == "null" || string(raw)[0] != '[' {
		t.Fatalf("parts_used 应为 JSON 数组，得到 %s", raw)
	}

	var parsed []map[string]any
	if err := json.Unmarshal(raw, &parsed); err != nil {
		t.Fatalf("parts_used 应为可解析的数组: %v", err)
	}
	if len(parsed) != 1 || parsed[0]["code"] != "AH850-CW02" {
		t.Fatalf("parts_used 内容不正确: %v", parsed)
	}
}

// 空值 / 非法 JSON 必须退化为空数组，避免前端拿到 null 或字符串。
func TestFaultRecordPartsUsedFallback(t *testing.T) {
	for _, in := range []string{"", "   ", "not-json", "{broken"} {
		item := faultRecordToItem(&domain.FaultRecord{PartsUsed: in, CreatedAt: time.Now().UTC()})
		raw, err := json.Marshal(item["parts_used"])
		if err != nil {
			t.Fatalf("序列化失败: %v", err)
		}
		if string(raw) != "[]" {
			t.Fatalf("parts_used=%q 应退化为 []，得到 %s", in, raw)
		}
	}
}
