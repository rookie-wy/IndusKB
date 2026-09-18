#!/usr/bin/env python
"""校验 Prometheus 告警规则与后端实际暴露的指标一致。

背景：告警规则引用了不存在的指标时，PromQL 求值结果为空集，规则会**永久沉默**——
比没有告警更危险，因为看板上"无告警"会被误读为"一切正常"。
本脚本把「规则引用的指标」与 metrics.go 中注册的指标做交叉比对，
可在 CI 中拦截这类漂移。

用法：
    python scripts/check_alerts.py
退出码：0 通过；1 发现问题；2 依赖缺失/文件缺失。
"""
from __future__ import annotations

import pathlib
import re
import sys

try:
    import yaml
except ImportError:  # pragma: no cover
    print("需要 PyYAML：pip install pyyaml", file=sys.stderr)
    sys.exit(2)

ROOT = pathlib.Path(__file__).resolve().parents[1]
ALERTS = ROOT / "deploy" / "prometheus" / "alerts.yml"
PROM_CONF = ROOT / "deploy" / "prometheus" / "prometheus.yml"
METRICS_SRC = ROOT / "backend" / "internal" / "infra" / "metrics" / "metrics.go"

# PromQL 内建 / 非本项目的指标名，无需在 metrics.go 注册
EXTERNAL_OK = {"up", "time", "timestamp", "vector", "absent", "scalar"}


def registered_metrics() -> set[str]:
    """从 metrics.go 提取本项目注册的指标名（含直方图衍生序列）。"""
    if not METRICS_SRC.exists():
        print(f"找不到指标定义文件：{METRICS_SRC}", file=sys.stderr)
        sys.exit(2)
    src = METRICS_SRC.read_text(encoding="utf-8")
    names = set(re.findall(r'Name:\s*"(induskb_[a-z_]+)"', src))
    if not names:
        print("未从 metrics.go 解析到任何指标名（正则可能已失效）", file=sys.stderr)
        sys.exit(2)

    expanded: set[str] = set()
    for n in names:
        expanded |= {n, f"{n}_bucket", f"{n}_count", f"{n}_sum"}
    return expanded


def main() -> int:
    if not ALERTS.exists():
        print(f"找不到告警规则文件：{ALERTS}", file=sys.stderr)
        return 2

    known = registered_metrics() | EXTERNAL_OK
    alerts = yaml.safe_load(ALERTS.read_text(encoding="utf-8")) or {}

    problems: list[str] = []
    rule_count = 0
    alert_names: list[str] = []
    metric_re = re.compile(r"\b([a-z][a-z0-9_]*?)(?:_bucket|_count|_sum)?\b")

    for group in alerts.get("groups", []):
        if "name" not in group:
            problems.append("存在缺少 name 的规则组")
        for rule in group.get("rules", []):
            rule_count += 1
            if "alert" not in rule or "expr" not in rule:
                problems.append(f"规则缺少 alert/expr 字段：{rule}")
                continue
            alert_names.append(rule["alert"])
            if rule.get("labels", {}).get("severity") not in {"critical", "warning", "info"}:
                problems.append(f"{rule['alert']} 的 severity 缺失或非法（应为 critical/warning/info）")
            expr = rule["expr"] if isinstance(rule["expr"], str) else str(rule["expr"])
            # 只校验形如 induskb_* 的项目自有指标
            for m in set(re.findall(r"\b(induskb_[a-z0-9_]*)\b", expr)):
                if m not in known:
                    problems.append(f"{rule['alert']} 引用了未注册的指标 {m}")

    if not rule_count:
        problems.append("告警规则为空")

    # 抓取配置必须指向真实存在的 job，否则 up==0 规则会误报
    if PROM_CONF.exists():
        prom = yaml.safe_load(PROM_CONF.read_text(encoding="utf-8")) or {}
        rule_files = prom.get("rule_files", [])
        if not any("alerts.yml" in str(rf) for rf in rule_files):
            problems.append("prometheus.yml 未引用 alerts.yml（规则不会被加载）")
        if not prom.get("scrape_configs"):
            problems.append("prometheus.yml 未配置任何抓取任务")
    else:
        problems.append(f"找不到抓取配置：{PROM_CONF}")

    print(f"指标定义：{len(known) - len(EXTERNAL_OK)} 个（含直方图衍生序列）")
    print(f"规则组：{len(alerts.get('groups', []))}，告警规则：{rule_count}")
    print("告警项：" + "、".join(alert_names))
    print()

    if problems:
        print("发现问题：", file=sys.stderr)
        for p in problems:
            print(f"  - {p}", file=sys.stderr)
        return 1

    print("告警规则与指标定义一致，抓取配置完整 ✅")
    return 0


if __name__ == "__main__":
    sys.exit(main())
