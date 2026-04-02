#!/usr/bin/env python3
"""Diagnose Google Search Ads account data and emit structured findings."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any, Dict, Iterable, List


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Diagnose a normalized Search Ads report.")
    parser.add_argument("--input", required=True, help="Path to normalized report JSON.")
    parser.add_argument("--format", choices=("json", "markdown"), default="json")
    parser.add_argument("--output", help="Optional output file path.")
    return parser.parse_args()


def load_json(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def pct_change(current: float | None, previous: float | None) -> float | None:
    if current is None or previous in (None, 0):
        return None
    return round(((current - previous) / previous) * 100, 1)


def token_set(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", (text or "").lower()))


def money(value: float | None) -> str:
    if value is None:
        return "-"
    return f"{value:,.2f}"


def percentage(value: float | None) -> str:
    if value is None:
        return "-"
    return f"{value * 100:.1f}%"


def build_overview(report: Dict[str, Any]) -> Dict[str, Any]:
    current = report["current"]["account"]
    compare = report["compare"]["account"]
    return {
        "current": current,
        "compare": compare,
        "changes": {
            "impressions_pct": pct_change(current["impressions"], compare["impressions"]),
            "clicks_pct": pct_change(current["clicks"], compare["clicks"]),
            "cost_pct": pct_change(current["cost"], compare["cost"]),
            "conversions_pct": pct_change(current["conversions"], compare["conversions"]),
            "ctr_pct": pct_change(current["ctr"], compare["ctr"]),
            "cvr_pct": pct_change(current["cvr"], compare["cvr"]),
            "cpa_pct": pct_change(current["cpa"], compare["cpa"]),
        },
    }


def top_items(items: Iterable[Dict[str, Any]], field: str, count: int = 3) -> List[Dict[str, Any]]:
    return sorted(items, key=lambda item: item.get(field, 0) or 0, reverse=True)[:count]


def add_finding(findings: List[Dict[str, Any]], finding: Dict[str, Any]) -> None:
    findings.append(finding)


def rule_high_impression_low_ctr(report: Dict[str, Any], findings: List[Dict[str, Any]]) -> None:
    current_account = report["current"]["account"]
    threshold = min(current_account["ctr"] * 0.7, 0.02 if current_account["ctr"] else 0.02)
    rows = [row for row in report["current"]["keywords"] if row["impressions"] >= 500 and row["ctr"] < threshold]
    if not rows:
        return
    evidence = [
        f"{row['keyword_text']} | Impr {row['impressions']} | CTR {percentage(row['ctr'])} | Match {row['match_type']}"
        for row in top_items(rows, "impressions")
    ]
    add_finding(findings, {
        "id": "high-impression-low-ctr",
        "priority": 1,
        "severity": "high",
        "title": "高展现但 CTR 偏低",
        "evidence": evidence,
        "hypothesis": ["关键词意图和广告文案贴合度不够", "匹配方式偏宽，导致展示流量不够精准"],
        "actions": [
            "先查看这些关键词对应的 search terms，筛掉高展现低点击的无关流量",
            "重写核心广告组标题，显式覆盖主要关键词和利益点",
            "对明显偏宽的关键词考虑收窄匹配方式",
        ],
        "expected_impact": "提升 CTR，减少无效展示，把预算集中到更相关的点击上。",
        "risk": "过度收窄匹配方式可能让流量进一步下滑，调整前先保留高意图词。",
        "confidence": 0.78,
    })


def rule_clicks_without_conversions(report: Dict[str, Any], findings: List[Dict[str, Any]]) -> None:
    current = report["current"]["account"]
    if current["clicks"] < 25 or current["conversions"] > 0:
        return
    top_terms = top_items(report["current"]["search_terms"], "cost")
    evidence = [f"账户当前点击 {current['clicks']} 次，花费 {money(current['cost'])}，转化 {current['conversions']}"]
    evidence.extend(
        f"{row['search_term']} | Cost {money(row['cost'])} | Clicks {row['clicks']} | Status {row['status']}"
        for row in top_terms[:3] if row.get("search_term")
    )
    add_finding(findings, {
        "id": "clicks-without-conversions",
        "priority": 1,
        "severity": "high",
        "title": "已有点击但没有转化",
        "evidence": evidence,
        "hypothesis": ["搜索词意图偏离成交目标", "落地页承接或转化路径存在问题", "转化追踪可能配置异常"],
        "actions": [
            "先确认转化追踪是否最近失效，再看流量质量",
            "优先审查高花费 search terms，找明显偏离购买意图的词",
            "检查广告承诺和落地页首屏是否一致，尤其是 CTA 与表单流程",
        ],
        "expected_impact": "尽快区分是流量问题、页面问题还是追踪问题，避免继续无效烧钱。",
        "risk": "如果先大规模停词，可能误杀还没积累足够数据的潜力词。",
        "confidence": 0.86,
    })


def rule_high_cpc_low_volume(report: Dict[str, Any], findings: List[Dict[str, Any]]) -> None:
    current = report["current"]["account"]
    rows = [
        row for row in report["current"]["keywords"]
        if row["clicks"] >= 1 and row["average_cpc"] >= max(current["average_cpc"] * 1.5, 3.0) and row["clicks"] < 15
    ]
    if not rows:
        return
    evidence = [
        f"{row['keyword_text']} | Avg CPC {money(row['average_cpc'])} | Clicks {row['clicks']} | Conv {row['conversions']}"
        for row in top_items(rows, "average_cpc")
    ]
    add_finding(findings, {
        "id": "high-cpc-low-volume",
        "priority": 2,
        "severity": "medium",
        "title": "CPC 偏高，但点击量没有撑起来",
        "evidence": evidence,
        "hypothesis": ["关键词竞争激烈，现有相关性或质量不足", "高价词和泛词混在一起，预算使用效率不高"],
        "actions": [
            "把高意图词和探索词拆开看，不要混用同一套判断标准",
            "给高 CPC 且仍要保留的词单独写更贴合广告",
            "如果高 CPC 词无转化，优先降级而不是继续加预算",
        ],
        "expected_impact": "降低高价低效点击占比，让预算回到更能出结果的搜索意图上。",
        "risk": "过快停掉高 CPC 词，可能同时失去少量高价值潜在客户。",
        "confidence": 0.7,
    })


def rule_search_term_drift(report: Dict[str, Any], findings: List[Dict[str, Any]]) -> None:
    keyword_tokens = set()
    for row in report["current"]["keywords"]:
        keyword_tokens |= token_set(row.get("keyword_text") or "")
    drift_rows = []
    for row in report["current"]["search_terms"]:
        overlap = token_set(row.get("search_term") or "") & keyword_tokens
        if row["cost"] >= 5 and row["conversions"] == 0 and not overlap:
            drift_rows.append(row)
    if not drift_rows:
        return
    evidence = [
        f"{row['search_term']} | Cost {money(row['cost'])} | Clicks {row['clicks']} | Status {row['status']}"
        for row in top_items(drift_rows, "cost")
    ]
    add_finding(findings, {
        "id": "search-term-drift",
        "priority": 1,
        "severity": "high",
        "title": "出现疑似跑偏的搜索词",
        "evidence": evidence,
        "hypothesis": ["当前匹配方式过宽，正在吃掉与核心关键词弱相关的查询", "账户还没把无效查询沉淀为否定词"],
        "actions": [
            "优先把这些 search terms 加入否定词候选清单",
            "检查对应 ad group 是否需要拆分或收窄匹配方式",
            "把高价值但未覆盖的 search term 反向整理成新关键词",
        ],
        "expected_impact": "减少跑偏流量，压低无效花费，提高后续点击和转化质量。",
        "risk": "否定词补得太激进，可能同时挡住长尾有效流量，先从明显不相关的词开始。",
        "confidence": 0.82,
    })


def rule_keyword_cost_concentration(report: Dict[str, Any], findings: List[Dict[str, Any]]) -> None:
    account_cost = report["current"]["account"]["cost"]
    if account_cost <= 0:
        return
    rows = []
    for row in report["current"]["keywords"]:
        share = row["cost"] / account_cost if account_cost else 0
        if share >= 0.25:
            rows.append((row, share))
    if not rows:
        return
    evidence = [f"{row['keyword_text']} | Cost {money(row['cost'])} | Share {share * 100:.1f}% | Conv {row['conversions']}" for row, share in rows[:3]]
    add_finding(findings, {
        "id": "keyword-cost-concentration",
        "priority": 2,
        "severity": "medium",
        "title": "少量关键词吞掉了大部分花费",
        "evidence": evidence,
        "hypothesis": ["预算过度集中在少数词上，结构分层不够清晰", "部分高花费词没有匹配到足够高的转化贡献"],
        "actions": [
            "单独复盘这些词的 search terms 和转化质量",
            "把高花费泛词与高意图词分开管理",
            "若连续多周期低效，考虑降级或暂停高花费无效词",
        ],
        "expected_impact": "避免预算被极少数低效词占满，提升整体账户可控性。",
        "risk": "如果只看短周期数据，可能误判正在学习期的关键词。",
        "confidence": 0.73,
    })


def rule_low_impressions(report: Dict[str, Any], findings: List[Dict[str, Any]]) -> None:
    current = report["current"]["account"]
    if current["impressions"] >= 500:
        return
    add_finding(findings, {
        "id": "low-impression-volume",
        "priority": 2,
        "severity": "medium",
        "title": "整体展现量偏低",
        "evidence": [f"当前周期总展现 {current['impressions']}，点击 {current['clicks']}，花费 {money(current['cost'])}"],
        "hypothesis": ["预算、出价、关键词覆盖或广告状态限制了流量入口"],
        "actions": [
            "先检查 campaign / ad group / ads 是否都处于可投状态",
            "确认预算或出价是否过低",
            "补足高意图关键词覆盖，再考虑扩量",
        ],
        "expected_impact": "先确保账户能稳定进入竞价，再谈优化点击和转化。",
        "risk": "只追求放量可能引入低质量流量，扩量前先守住相关性。",
        "confidence": 0.66,
    })


def rule_low_cvr(report: Dict[str, Any], findings: List[Dict[str, Any]]) -> None:
    current = report["current"]["account"]
    if current["clicks"] < 25 or current["cvr"] >= 0.02:
        return
    add_finding(findings, {
        "id": "low-cvr",
        "priority": 2,
        "severity": "medium",
        "title": "点击不少，但转化率偏低",
        "evidence": [f"当前点击 {current['clicks']}，转化 {current['conversions']}，CVR {percentage(current['cvr'])}"],
        "hypothesis": ["落地页承接和搜索意图不一致", "CTA、表单、支付或咨询路径存在摩擦"],
        "actions": [
            "按高点击关键词逐一核对对应落地页是否兑现广告承诺",
            "优先检查首屏信息、CTA 和转化路径是否顺畅",
            "如果近期改过页面，优先对照改版前后数据",
        ],
        "expected_impact": "提高现有点击的转化效率，不靠单纯加流量来放大问题。",
        "risk": "如果转化 tracking 本身异常，先修页面可能会误判问题来源。",
        "confidence": 0.74,
    })


def rule_cpa_worsened(report: Dict[str, Any], findings: List[Dict[str, Any]]) -> None:
    current = report["current"]["account"]
    compare = report["compare"]["account"]
    if current["conversions"] <= 0 or compare["conversions"] <= 0:
        return
    if current["cpa"] is None or compare["cpa"] is None or current["cpa"] < compare["cpa"] * 1.3:
        return
    add_finding(findings, {
        "id": "cpa-worsened",
        "priority": 1,
        "severity": "high",
        "title": "CPA 相比对比期明显恶化",
        "evidence": [f"当前 CPA {money(current['cpa'])}，对比期 CPA {money(compare['cpa'])}", f"当前转化 {current['conversions']}，对比期转化 {compare['conversions']}"],
        "hypothesis": ["花费增长快于转化增长", "低质量流量占比提高，或高意图流量份额下降"],
        "actions": [
            "先保住低 CPA 的高意图关键词和广告组",
            "缩减高花费低回报流量",
            "避免同一周期内同时更改过多变量，便于复盘",
        ],
        "expected_impact": "尽快止住 CPA 恶化趋势，恢复更可控的获客成本。",
        "risk": "过度保守会牺牲扩量空间，先按优先级试小步调整。",
        "confidence": 0.8,
    })


def summarize_next_review(findings: List[Dict[str, Any]]) -> List[str]:
    if not findings:
        return ["当前没有明显高优先级异常，建议 7 天后按同样口径复查。"]
    if any(finding["severity"] == "high" for finding in findings):
        return [
            "建议 48 小时内先处理最高优先级问题，再复查是否止住无效花费。",
            "如果做了否定词或匹配方式调整，复查时优先看 CTR、无效花费和搜索词质量。",
        ]
    return ["建议 7 天内完成本轮优化动作，并在下一个完整周期复查。"]


def build_diagnosis(report: Dict[str, Any]) -> Dict[str, Any]:
    findings: List[Dict[str, Any]] = []
    rule_high_impression_low_ctr(report, findings)
    rule_clicks_without_conversions(report, findings)
    rule_high_cpc_low_volume(report, findings)
    rule_search_term_drift(report, findings)
    rule_keyword_cost_concentration(report, findings)
    rule_low_impressions(report, findings)
    rule_low_cvr(report, findings)
    rule_cpa_worsened(report, findings)
    findings.sort(key=lambda item: (item["priority"], {"high": 0, "medium": 1, "low": 2}[item["severity"]]))
    overview = build_overview(report)
    root_causes: List[str] = []
    for finding in findings[:3]:
        for hypothesis in finding["hypothesis"]:
            if hypothesis not in root_causes:
                root_causes.append(hypothesis)
    action_items = [{
        "title": finding["title"],
        "problem": finding["title"],
        "evidence": finding["evidence"],
        "possible_causes": finding["hypothesis"],
        "recommended_actions": finding["actions"],
        "expected_impact": finding["expected_impact"],
        "risk": finding["risk"],
        "confidence": finding["confidence"],
    } for finding in findings[:3]]
    return {
        "meta": report["meta"],
        "account_overview": overview,
        "findings": findings,
        "root_cause_hypotheses": root_causes,
        "priority_action_items": action_items,
        "next_review_recommendations": summarize_next_review(findings),
        "notes": [
            "所有原因判断都基于数据迹象推断，不是账户内部事实。",
            "如果转化追踪字段不完整，请先排查 tracking，再解释 CVR / CPA。",
        ],
    }


def render_markdown(diagnosis: Dict[str, Any]) -> str:
    current = diagnosis["account_overview"]["current"]
    changes = diagnosis["account_overview"]["changes"]
    lines = [
        f"# Google Ads 诊断报告 - {diagnosis['meta']['customer_id']}",
        "",
        "## 账户概览",
        "",
        f"- 当前周期：展示 {current['impressions']}，点击 {current['clicks']}，CTR {percentage(current['ctr'])}，花费 {money(current['cost'])}，转化 {current['conversions']}，CPA {money(current['cpa'])}",
        f"- 环比变化：展示 {changes['impressions_pct']}%，点击 {changes['clicks_pct']}%，花费 {changes['cost_pct']}%，转化 {changes['conversions_pct']}%",
        "",
        "## 主要问题",
        "",
    ]
    if diagnosis["findings"]:
        for index, finding in enumerate(diagnosis["findings"], start=1):
            lines.append(f"{index}. {finding['title']}（优先级 P{finding['priority']} / {finding['severity']}）")
    else:
        lines.append("1. 当前没有触发明显的高优先级告警。")
    lines.extend(["", "## 原因判断", ""])
    if diagnosis["root_cause_hypotheses"]:
        for item in diagnosis["root_cause_hypotheses"]:
            lines.append(f"- {item}")
    else:
        lines.append("- 当前数据没有形成明确异常模式，建议继续观察。")
    lines.extend(["", "## 优先级动作清单", ""])
    if diagnosis["priority_action_items"]:
        for item in diagnosis["priority_action_items"]:
            lines.append(f"### {item['title']}")
            lines.append(f"- 问题：{item['problem']}")
            lines.append("- 证据：")
            for evidence in item["evidence"]:
                lines.append(f"  - {evidence}")
            lines.append("- 可能原因：")
            for cause in item["possible_causes"]:
                lines.append(f"  - {cause}")
            lines.append("- 建议动作：")
            for action in item["recommended_actions"]:
                lines.append(f"  - {action}")
            lines.append(f"- 预期影响：{item['expected_impact']}")
            lines.append(f"- 风险/注意事项：{item['risk']}")
            lines.append("")
    else:
        lines.extend(["- 暂无需要立即处理的动作。", ""])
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
    report = load_json(args.input)
    diagnosis = build_diagnosis(report)
    if args.format == "json":
        write_output(json.dumps(diagnosis, ensure_ascii=False, indent=2), args.output)
    else:
        write_output(render_markdown(diagnosis), args.output)


if __name__ == "__main__":
    main()
