# 智能找物 `/api/ai/search` 四类场景抽测留证

> 负责人：叶浚轩（智能体）
> 测试日期：2026-12-02
> 环境说明：本机无 MySQL 服务，使用 SQLite 内存库 + 等价建表（`product` / `campus` / `category` / `product_image` / `agent_session`）验证 SQL 逻辑；模型调用通过 mock 与「未配置 Key」两种方式模拟。真实 MySQL 部署后需按同样输入复跑一遍。
> 对应任务：任务 1（SQL 规则版）、任务 2（接模型）、任务 3（降级开关）。

## 结论

四类场景全部通过。硬条件由后端 SQL 执行，只返回 `on_sale`；模型超时、未配置 Key 时均回落到 SQL 规则解析并返回 `degraded=true`，列表仍为真实在售商品，不编造。

## 测试结果

| 场景 | 输入 | 期望 | 实际 | 通过 |
|---|---|---|---|---|
| 正常 | `300 以内，大学城的自行车` | 模型解析出 `campusId=1`、`priceMax=300`、`keyword=自行车`；返回真实在售自行车；`degraded=false` | `degraded=false`，`rawConditions.campusId=1`、`priceMax=300.0`、`keyword=自行车`，返回 `productId=1003`（自行车，280 元，`on_sale`） | ✅ |
| 无结果 | `大学城的无人机` | 返回空列表，不编造、不自动放宽；`degraded=false` | `degraded=false`，`cards=[]`、`total=0`，回复提示调整条件 | ✅ |
| 超时 | `自行车 300`（模拟模型超时） | 回落 SQL 规则解析，`degraded=true`，仍返回真实商品 | `degraded=true`，`rawConditions.priceMax=300.0`、`keyword=自行车`，返回 `productId=1003` | ✅ |
| 无 Key | `显示器 300`（未配置 `AI_API_KEY`） | 回落 SQL 规则解析，`degraded=true`，关键词 + 价格过滤返回真实商品 | `degraded=true`，`rawConditions.priceMax=300.0`、`keyword=显示器`，返回 `productId=1001`（AOC 24 英寸显示器，260 元） | ✅ |

## 关键返回片段

正常场景：

```json
{
  "degraded": false,
  "rawConditions": {
    "campusId": 1,
    "campusName": "大学城校区",
    "categoryId": null,
    "priceMax": 300.0,
    "keyword": "自行车",
    "purpose": null
  },
  "cards": [
    {
      "productId": 1003,
      "title": "自行车 26 寸山地车",
      "price": 280.0,
      "status": "on_sale"
    }
  ],
  "total": 1
}
```

无 Key 降级场景：

```json
{
  "degraded": true,
  "rawConditions": {
    "campusId": null,
    "campusName": null,
    "categoryId": null,
    "priceMax": 300.0,
    "keyword": "显示器",
    "purpose": null
  },
  "cards": [
    {
      "productId": 1001,
      "title": "AOC 24 英寸显示器",
      "price": 260.0,
      "status": "on_sale"
    }
  ],
  "total": 1
}
```

## 说明

- `db/seed.sql` 当前没有自行车商品，上表中的「自行车」为测试环境临时插入，用于验证关键词 + 价格解析链路；正式库验收可用 `显示器 300`（命中 AOC 显示器），或由柯燕纯在种子数据中补充自行车后再按上表复验。
- 「超时」与「无 Key」的 `degraded=true` 是降级成功标记，接口仍返回 HTTP 200，不会抛 5xx。
