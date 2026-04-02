---
name: google-ads-coach
description: >
  Diagnose Google Search Ads performance and turn account data into beginner-friendly
  optimization advice. Use when asked to review Google Ads results, explain why
  conversions dropped, investigate low CTR / high CPC / low impression volume,
  audit search terms, prioritize next optimization actions, or prepare recurring
  Google Ads health checks. Trigger phrases: "Google Ads", "Search Ads", "CTR 低",
  "没转化", "高 CPC", "搜索词", "广告诊断", "广告巡检", "复盘 customer id".
---

# Google Ads Coach

把 Google Search Ads 的只读数据拉下来，整理成新手可执行的诊断与优化建议。

## 适用边界

- 只服务 `Google Search Ads`
- 只做 `读取 + 诊断 + 建议`
- 不直接改账户，不提交否定词，不改预算，不调出价
- 如果用户要求自动执行改动，先停下来确认风险，再输出待执行清单

## 先确认输入

默认需要以下输入：

- `customer_id`：必填
- `date_range`：默认 `last_7_days`
- `compare_range`：默认 `previous_7_days`
- `goal_type`：默认 `conversions`
- `notes`：可选，记录近期做过的调整、促销、落地页改版等背景

如果用户没给完整输入，优先补最关键的：

1. `customer_id`
2. 分析时间窗
3. 最近是否做过改动

## 先读哪些文件

执行前按需读取：

1. `references/01-metrics-glossary.md`
   - 当你需要用通俗语言解释 CTR、CVR、CPA、Impression Share 之间关系时读取
2. `references/02-diagnosis-playbook.md`
   - 当你需要判断问题、排序优先级、生成建议动作时读取
3. `references/03-gaql-recipes.md`
   - 当你需要调整 GAQL 查询或排查 Google Ads API 字段时读取

## 环境要求

脚本基于 Google Ads API REST 只读访问，依赖以下环境变量：

- `GOOGLE_ADS_DEVELOPER_TOKEN`
- `GOOGLE_ADS_CLIENT_ID`
- `GOOGLE_ADS_CLIENT_SECRET`
- `GOOGLE_ADS_REFRESH_TOKEN`
- `GOOGLE_ADS_CUSTOMER_ID`：可作为默认 customer id
- `GOOGLE_ADS_LOGIN_CUSTOMER_ID`：MCC 场景可选

脚本使用 Python 3.11+ 标准库实现。Windows 环境优先用 `py -3` 运行。

## 工作流

按这个顺序执行，不要跳步：

1. 校验凭证和 `customer_id`
2. 运行 `scripts/fetch_search_ads_report.py`
3. 确认输出里包含 `account / campaigns / ad_groups / keywords / search_terms`
4. 运行 `scripts/diagnose_search_account.py`
5. 若需要给用户可直接阅读的结论，运行 `scripts/render_review_report.py`
6. 用新手友好的中文总结结果，明确区分“数据事实”和“推断原因”

## 推荐命令

```bash
py -3 scripts/fetch_search_ads_report.py --customer-id 1234567890 --output out\report.json
py -3 scripts/diagnose_search_account.py --input out\report.json --format json --output out\diagnosis.json
py -3 scripts/render_review_report.py --input out\diagnosis.json --output out\review.md
```

## 输出要求

每次输出固定包含 5 段：

1. `账户概览`
2. `主要问题`
3. `原因判断`
4. `优先级动作清单`
5. `下次复查建议`

动作清单必须包含：

- 问题
- 证据
- 可能原因
- 建议动作
- 预期影响
- 风险 / 注意事项

## 诊断原则

- 先找最贵的问题，不要先讲最细的问题
- 先讲能马上执行的动作，不要先讲抽象理论
- 明确写出“这是基于数据迹象的推断，不是账户内部事实”
- 如果转化字段缺失，降级为流量质量诊断，并提示结论可信度下降
- 如果搜索词为空，不要臆断，提示用户追加 Search Terms 维度或检查权限

## 问答模式

当用户直接提问时：

- 优先围绕用户问题组织答案
- 保留完整诊断结构，但把最相关问题放前面
- 语言尽量像“教练带看账户”，不要像 Google Ads 文档

示例：

- `帮我看这个 customer id 最近 7 天为什么没转化`
- `CTR 低要先改广告文案还是关键词`
- `这周 Google Ads 烧钱但没单，先查什么`

## 巡检模式

当用户要定时跑任务时：

- 共用同一诊断链路
- 输出更像健康检查摘要
- 重点强调“本期变化 + 优先动作 + 下次复查时间”
- 不在 Skill 内硬编码调度；调度交给 automation

## 失败处理

- 凭证缺失：明确列出缺哪个环境变量
- API 返回 401 / 403：优先提示 OAuth 或 developer token 问题
- API 返回空数据：提示时间窗、campaign 类型、账户活跃度或权限问题
- 字段缺失：保留已有诊断，标记对应结论的低置信度
