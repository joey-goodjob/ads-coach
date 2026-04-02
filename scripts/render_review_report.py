#!/usr/bin/env python3
"""Render a diagnosis JSON file into a coach-style Markdown report."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Dict


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Render Google Ads diagnosis JSON to Markdown.")
    parser.add_argument("--input", required=True, help="Path to diagnosis JSON.")
    parser.add_argument("--output", help="Optional Markdown output path.")
    return parser.parse_args()


def load_json(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def money(value: float | None) -> str:
    if value is None:
        return "-"
    return f"{value:,.2f}"


def percentage(value: float | None) -> str:
    if value is None:
        return "-"
    return f"{value * 100:.1f}%"


def render(diagnosis: Dict[str, Any]) -> str:
    current = diagnosis["account_overview"]["current"]
    changes = diagnosis["account_overview"]["changes"]
    lines = [
        f"# Google Ads 优化教练复盘 - {diagnosis['meta']['customer_id']}",
        "",
        "## 账户概览",
        "",
        f"- 当前周期：展示 {current['impressions']}，点击 {current['clicks']}，CTR {percentage(current['ctr'])}，花费 {money(current['cost'])}，转化 {current['conversions']}，CPA {money(current['cpa'])}",
        f"- 对比期变化：展示 {changes['impressions_pct']}%，点击 {changes['clicks_pct']}%，花费 {changes['cost_pct']}%，转化 {changes['conversions_pct']}%",
        "",
        "## 主要问题",
        "",
    ]
    if diagnosis["findings"]:
        for index, finding in enumerate(diagnosis["findings"], start=1):
            lines.append(f"{index}. {finding['title']}：{finding['evidence'][0]}")
    else:
        lines.append("1. 当前没有触发明显高优先级问题。")
    lines.extend(["", "## 原因判断", ""])
    for cause in diagnosis["root_cause_hypotheses"] or ["当前异常信号不强，先继续观察。"]:
        lines.append(f"- {cause}")
    lines.extend(["", "## 优先级动作清单", ""])
    if diagnosis["priority_action_items"]:
        for item in diagnosis["priority_action_items"]:
            lines.append(f"### {item['title']}")
            lines.append(f"- 问题：{item['problem']}")
            lines.append(f"- 证据：{'; '.join(item['evidence'])}")
            lines.append(f"- 可能原因：{'; '.join(item['possible_causes'])}")
            lines.append(f"- 建议动作：{'; '.join(item['recommended_actions'])}")
            lines.append(f"- 预期影响：{item['expected_impact']}")
            lines.append(f"- 风险/注意事项：{item['risk']}")
            lines.append("")
    else:
        lines.extend(["- 暂无立即动作。", ""])
    lines.append("## 下次复查建议")
    lines.append("")
    for item in diagnosis["next_review_recommendations"]:
        lines.append(f"- {item}")
    lines.append("")
    for note in diagnosis["notes"]:
        lines.append(f"> {note}")
    return "\n".join(lines)


def write_output(content: str, output: str | None) -> None:
    if output:
        with open(output, "w", encoding="utf-8") as handle:
            handle.write(content)
            if not content.endswith("\n"):
                handle.write("\n")
    else:
        sys.stdout.write(content)
        if not content.endswith("\n"):
            sys.stdout.write("\n")


def main() -> None:
    args = parse_args()
    diagnosis = load_json(args.input)
    write_output(render(diagnosis), args.output)


if __name__ == "__main__":
    main()
