# GAQL 配方

这份文件收纳第一版用到的常用 Google Ads API REST 查询模板。

## 接口说明

- Token 刷新接口：`POST https://oauth2.googleapis.com/token`
- Google Ads REST 搜索流接口：
  `POST https://googleads.googleapis.com/v22/customers/{customer_id}/googleAds:searchStream`

请求头：

```text
Authorization: Bearer {access_token}
developer-token: {GOOGLE_ADS_DEVELOPER_TOKEN}
login-customer-id: {GOOGLE_ADS_LOGIN_CUSTOMER_ID}   # 可选
Content-Type: application/json
```

## Campaign 汇总

```sql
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
WHERE
  campaign.advertising_channel_type = 'SEARCH'
  AND segments.date BETWEEN '2026-03-01' AND '2026-03-07'
```

## Ad Group 汇总

```sql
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
WHERE
  campaign.advertising_channel_type = 'SEARCH'
  AND segments.date BETWEEN '2026-03-01' AND '2026-03-07'
```

## Keyword 维度

```sql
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
WHERE
  campaign.advertising_channel_type = 'SEARCH'
  AND ad_group_criterion.status != 'REMOVED'
  AND segments.date BETWEEN '2026-03-01' AND '2026-03-07'
```

## Search Term 维度

```sql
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
WHERE
  campaign.advertising_channel_type = 'SEARCH'
  AND segments.date BETWEEN '2026-03-01' AND '2026-03-07'
```

## 使用建议

- 第一版优先使用 `searchStream`，方便处理大结果集
- 先按一个统一时间窗拉 current，再拉 compare
- 如果接口返回空数据，优先检查：
  - customer id 是否正确
  - campaign 是否真的是 Search
  - 时间窗是否过短
  - 账号是否活跃

## 字段解释

- `metrics.cost_micros`：微单位货币，需要除以 1,000,000
- `metrics.conversions_value`：转化价值，如果账户未配置价值会偏低或为 0
- `search_term_view.status`：可辅助判断当前搜索词是否已被明确覆盖或排除

## 本 Skill 的标准化输出

抓数脚本会把原始响应整理为：

```json
{
  "meta": {},
  "current": {
    "account": {},
    "campaigns": [],
    "ad_groups": [],
    "keywords": [],
    "search_terms": []
  },
  "compare": {
    "account": {},
    "campaigns": [],
    "ad_groups": [],
    "keywords": [],
    "search_terms": []
  }
}
```
