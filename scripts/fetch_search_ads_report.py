#!/usr/bin/env python3
"""Fetch Google Search Ads data through the Google Ads REST API."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, Iterable, List, Tuple

API_VERSION = "v22"
TOKEN_URL = "https://oauth2.googleapis.com/token"
ADS_ENDPOINT = "https://googleads.googleapis.com/{version}/customers/{customer_id}/googleAds:searchStream"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Fetch Google Search Ads diagnostics data.")
    parser.add_argument("--customer-id", help="Google Ads customer id. Defaults to env GOOGLE_ADS_CUSTOMER_ID.")
    parser.add_argument("--date-range", default="last_7_days", help="Current date range preset or YYYY-MM-DD:YYYY-MM-DD.")
    parser.add_argument("--compare-range", default="previous_7_days", help="Compare date range preset or YYYY-MM-DD:YYYY-MM-DD.")
    parser.add_argument("--goal-type", default="conversions", help="Optimization goal label stored in output metadata.")
    parser.add_argument("--output", help="Write normalized JSON to this path. Defaults to stdout.")
    return parser.parse_args()


def require_env(name: str, optional: bool = False) -> str:
    value = os.environ.get(name, "").strip()
    if value or optional:
        return value
    raise SystemExit(f"Missing required environment variable: {name}")


def resolve_range(label: str, today: dt.date | None = None) -> Tuple[str, str]:
    today = today or dt.date.today()
    presets = {
        "last_7_days": (today - dt.timedelta(days=7), today - dt.timedelta(days=1)),
        "previous_7_days": (today - dt.timedelta(days=14), today - dt.timedelta(days=8)),
        "last_14_days": (today - dt.timedelta(days=14), today - dt.timedelta(days=1)),
        "previous_14_days": (today - dt.timedelta(days=28), today - dt.timedelta(days=15)),
        "last_30_days": (today - dt.timedelta(days=30), today - dt.timedelta(days=1)),
        "previous_30_days": (today - dt.timedelta(days=60), today - dt.timedelta(days=31)),
        "yesterday": (today - dt.timedelta(days=1), today - dt.timedelta(days=1)),
    }
    if label in presets:
        start, end = presets[label]
        return start.isoformat(), end.isoformat()
    if ":" in label:
        start_text, end_text = label.split(":", 1)
        dt.date.fromisoformat(start_text)
        dt.date.fromisoformat(end_text)
        return start_text, end_text
    raise SystemExit(f"Unsupported date range: {label}")


def refresh_access_token() -> str:
    payload = urllib.parse.urlencode(
        {
            "client_id": require_env("GOOGLE_ADS_CLIENT_ID"),
            "client_secret": require_env("GOOGLE_ADS_CLIENT_SECRET"),
            "refresh_token": require_env("GOOGLE_ADS_REFRESH_TOKEN"),
            "grant_type": "refresh_token",
        }
    ).encode("utf-8")
    request = urllib.request.Request(TOKEN_URL, data=payload, method="POST")
    request.add_header("Content-Type", "application/x-www-form-urlencoded")
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            data = json.load(response)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise SystemExit(f"Failed to refresh OAuth token: {exc.code} {body}") from exc
    return data["access_token"]


def post_gaql(customer_id: str, query: str, access_token: str) -> List[Dict[str, Any]]:
    url = ADS_ENDPOINT.format(version=API_VERSION, customer_id=customer_id)
    payload = json.dumps({"query": query}).encode("utf-8")
    request = urllib.request.Request(url, data=payload, method="POST")
    request.add_header("Authorization", f"Bearer {access_token}")
    request.add_header("developer-token", require_env("GOOGLE_ADS_DEVELOPER_TOKEN"))
    request.add_header("Content-Type", "application/json")
    login_customer_id = require_env("GOOGLE_ADS_LOGIN_CUSTOMER_ID", optional=True)
    if login_customer_id:
        request.add_header("login-customer-id", login_customer_id)
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            chunks = json.load(response)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise SystemExit(f"Google Ads API request failed: {exc.code} {body}") from exc
    results: List[Dict[str, Any]] = []
    for chunk in chunks:
        results.extend(chunk.get("results", []))
    return results


def safe_float(value: Any) -> float:
    if value in (None, ""):
        return 0.0
    return float(value)


def build_metrics(metrics: Dict[str, Any]) -> Dict[str, float]:
    impressions = int(metrics.get("impressions", 0) or 0)
    clicks = int(metrics.get("clicks", 0) or 0)
    cost_micros = int(metrics.get("costMicros", 0) or 0)
    conversions = safe_float(metrics.get("conversions", 0))
    conversions_value = safe_float(metrics.get("conversionsValue", 0))
    cost = cost_micros / 1_000_000
    ctr = (clicks / impressions) if impressions else 0.0
    average_cpc = (cost / clicks) if clicks else 0.0
    cvr = (conversions / clicks) if clicks else 0.0
    cpa = (cost / conversions) if conversions else None
    return {
        "impressions": impressions,
        "clicks": clicks,
        "cost_micros": cost_micros,
        "cost": round(cost, 2),
        "conversions": round(conversions, 2),
        "conversions_value": round(conversions_value, 2),
        "ctr": round(ctr, 4),
        "average_cpc": round(average_cpc, 2),
        "cvr": round(cvr, 4),
        "cpa": round(cpa, 2) if cpa is not None else None,
    }


def normalize_campaign(row: Dict[str, Any]) -> Dict[str, Any]:
    campaign = row.get("campaign", {})
    item = {
        "campaign_id": campaign.get("id"),
        "campaign_name": campaign.get("name"),
        "status": campaign.get("status"),
        "channel_type": campaign.get("advertisingChannelType"),
    }
    item.update(build_metrics(row.get("metrics", {})))
    return item


def normalize_ad_group(row: Dict[str, Any]) -> Dict[str, Any]:
    campaign = row.get("campaign", {})
    ad_group = row.get("adGroup", {})
    item = {
        "campaign_id": campaign.get("id"),
        "campaign_name": campaign.get("name"),
        "ad_group_id": ad_group.get("id"),
        "ad_group_name": ad_group.get("name"),
        "status": ad_group.get("status"),
    }
    item.update(build_metrics(row.get("metrics", {})))
    return item


def normalize_keyword(row: Dict[str, Any]) -> Dict[str, Any]:
    campaign = row.get("campaign", {})
    ad_group = row.get("adGroup", {})
    criterion = row.get("adGroupCriterion", {})
    keyword = criterion.get("keyword", {})
    item = {
        "campaign_id": campaign.get("id"),
        "campaign_name": campaign.get("name"),
        "ad_group_id": ad_group.get("id"),
        "ad_group_name": ad_group.get("name"),
        "criterion_id": criterion.get("criterionId"),
        "status": criterion.get("status"),
        "keyword_text": keyword.get("text"),
        "match_type": keyword.get("matchType"),
    }
    item.update(build_metrics(row.get("metrics", {})))
    return item


def normalize_search_term(row: Dict[str, Any]) -> Dict[str, Any]:
    campaign = row.get("campaign", {})
    ad_group = row.get("adGroup", {})
    view = row.get("searchTermView", {})
    item = {
        "campaign_id": campaign.get("id"),
        "campaign_name": campaign.get("name"),
        "ad_group_id": ad_group.get("id"),
        "ad_group_name": ad_group.get("name"),
        "search_term": view.get("searchTerm"),
        "status": view.get("status"),
    }
    item.update(build_metrics(row.get("metrics", {})))
    return item


def summarize_account(items: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    totals = {
        "impressions": 0,
        "clicks": 0,
        "cost_micros": 0,
        "conversions": 0.0,
        "conversions_value": 0.0,
    }
    for item in items:
        totals["impressions"] += int(item.get("impressions", 0))
        totals["clicks"] += int(item.get("clicks", 0))
        totals["cost_micros"] += int(item.get("cost_micros", 0))
        totals["conversions"] += float(item.get("conversions", 0) or 0)
        totals["conversions_value"] += float(item.get("conversions_value", 0) or 0)
    return build_metrics(totals)


def top_n(items: List[Dict[str, Any]], field: str, count: int = 10) -> List[Dict[str, Any]]:
    return sorted(items, key=lambda item: item.get(field, 0) or 0, reverse=True)[:count]


def build_queries(start: str, end: str) -> Dict[str, str]:
    date_filter = f"segments.date BETWEEN '{start}' AND '{end}'"
    return {
        "campaigns": f"""
            SELECT
              campaign.id,
              campaign.name,
              campaign.status,
              campaign.advertising_channel_type,
              metrics.impressions,
              metrics.clicks,
              metrics.cost_micros,
              metrics.conversions,
              metrics.conversions_value
            FROM campaign
            WHERE campaign.advertising_channel_type = 'SEARCH'
              AND {date_filter}
        """,
        "ad_groups": f"""
            SELECT
              campaign.id,
              campaign.name,
              ad_group.id,
              ad_group.name,
              ad_group.status,
              metrics.impressions,
              metrics.clicks,
              metrics.cost_micros,
              metrics.conversions,
              metrics.conversions_value
            FROM ad_group
            WHERE campaign.advertising_channel_type = 'SEARCH'
              AND {date_filter}
        """,
        "keywords": f"""
            SELECT
              campaign.id,
              campaign.name,
              ad_group.id,
              ad_group.name,
              ad_group_criterion.criterion_id,
              ad_group_criterion.status,
              ad_group_criterion.keyword.text,
              ad_group_criterion.keyword.match_type,
              metrics.impressions,
              metrics.clicks,
              metrics.cost_micros,
              metrics.conversions,
              metrics.conversions_value
            FROM keyword_view
            WHERE campaign.advertising_channel_type = 'SEARCH'
              AND ad_group_criterion.status != 'REMOVED'
              AND {date_filter}
        """,
        "search_terms": f"""
            SELECT
              campaign.id,
              campaign.name,
              ad_group.id,
              ad_group.name,
              search_term_view.search_term,
              search_term_view.status,
              metrics.impressions,
              metrics.clicks,
              metrics.cost_micros,
              metrics.conversions,
              metrics.conversions_value
            FROM search_term_view
            WHERE campaign.advertising_channel_type = 'SEARCH'
              AND {date_filter}
        """,
    }


def fetch_period(customer_id: str, access_token: str, start: str, end: str) -> Dict[str, Any]:
    queries = build_queries(start, end)
    campaigns = [normalize_campaign(row) for row in post_gaql(customer_id, queries["campaigns"], access_token)]
    ad_groups = [normalize_ad_group(row) for row in post_gaql(customer_id, queries["ad_groups"], access_token)]
    keywords = [normalize_keyword(row) for row in post_gaql(customer_id, queries["keywords"], access_token)]
    search_terms = [normalize_search_term(row) for row in post_gaql(customer_id, queries["search_terms"], access_token)]
    return {
        "account": summarize_account(campaigns),
        "campaigns": campaigns,
        "ad_groups": ad_groups,
        "keywords": keywords,
        "search_terms": search_terms,
        "top_campaigns": top_n(campaigns, "cost"),
        "top_keywords": top_n(keywords, "cost"),
        "top_search_terms": top_n(search_terms, "cost"),
    }


def write_output(path: str | None, payload: Dict[str, Any]) -> None:
    content = json.dumps(payload, ensure_ascii=False, indent=2)
    if path:
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content + "\n")
    else:
        sys.stdout.write(content + "\n")


def main() -> None:
    args = parse_args()
    customer_id = (args.customer_id or os.environ.get("GOOGLE_ADS_CUSTOMER_ID", "")).replace("-", "").strip()
    if not customer_id:
        raise SystemExit("Missing customer id. Provide --customer-id or GOOGLE_ADS_CUSTOMER_ID.")
    current_start, current_end = resolve_range(args.date_range)
    compare_start, compare_end = resolve_range(args.compare_range)
    access_token = refresh_access_token()
    payload = {
        "meta": {
            "source": "google-ads-rest",
            "api_version": API_VERSION,
            "goal_type": args.goal_type,
            "customer_id": customer_id,
            "fetched_at": dt.datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
            "date_ranges": {
                "current": {"label": args.date_range, "start": current_start, "end": current_end},
                "compare": {"label": args.compare_range, "start": compare_start, "end": compare_end},
            },
        },
        "current": fetch_period(customer_id, access_token, current_start, current_end),
        "compare": fetch_period(customer_id, access_token, compare_start, compare_end),
    }
    write_output(args.output, payload)


if __name__ == "__main__":
    main()
