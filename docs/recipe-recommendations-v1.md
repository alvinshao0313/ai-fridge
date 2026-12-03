# 菜谱推荐第一轮 / Recipe recommendations v1

## 已实现与尚未接通的区别

本分支新增 CloudBase HTTP 模式下的只读推荐接口，复用既有测试口令和库存 RPC，不修改数据库、不自动部署。
当前已部署的 bf99d5d 没有这些接口；需要新构建并上传后才可云端调用。

- GET /api/v1/recipes/recommendations?household_id=<UUID>：按服务端当前库存推荐。
- POST /api/v1/recipes/recommendations：勾选批次、all/any 食材条件、人份、排除食材、请求级新鲜度参考。
- GET /api/v1/recipes/{recipe_id}：本地菜谱教程。
- 全部沿用 X-AI-Fridge-Test-Token；不增加端口、收费服务或额外密钥。

## 数据与排序

随包提供24道项目原创基础模板，不声称接入外部菜谱服务、覆盖所有组合或完成营养/过敏原审查。
先按主料足量、计量待确认、缺料分组；同组优先匹配临近参考日期或用户标记优先使用的批次，其次参考覆盖率与购入时间。
采购日期不是新鲜度。没有参考数据时明确告警，不凭空生成保鲜天数。
超出自行记录参考日期或标记 do_not_use 的批次排除使用；缺料候选仍可能含该食材，但不会分配被排除的批次。
数量/重量不混算，鸡蛋的个/枚是相同计数写法，盒/袋不互换。每道菜独立匹配当前库存，不占用库存或批量保证整套菜单足量。

## 新鲜度的未完成部分（不可隐瞒）

现有云端库存 RPC 尚不返回持久化的新鲜度信息。本轮 POST freshness_hints 仅作用于当前请求，响应固定 freshness_persisted=false。
GET 自动模式因此只能基于剩余库存与购入时间的同分排序；真正跨设备的新鲜度保存、带来源和储存条件的保鲜规则库仍待实现。
独立电脑预览可按库存单元保存本机参考标记/日期，这不等于云端已经保存。

## 请求示例

```json
{"household_id":"a24a1127-b5ba-4cdf-8506-1c92e1c0c8a2","mode":"selected","selected_lot_ids":["ebde0fd6-946e-4dd0-ad58-d6fc9803d041"],"selection_match":"all","servings":2,"freshness_hints":[{"lot_id":"ebde0fd6-946e-4dd0-ad58-d6fc9803d041","state":"use_soon"}]}
```

主料剩余量由后端读取，不接收客户端伪造的库存；所选批次和参考数据必须属于查询快照。
词典沿用现有 RPC 的100条上限，超出且无法匹配的批次会明确提示并跳过；当前用户云端69种词典不触及该上限。
库存查询沿用当前单人测试权限，不是正式多用户家庭隔离。

## 做完菜才扣库存

推荐和教程接口不写库存。独立电脑演示允许确认多项实际用量后，在本机事务中更新并保留事件，支持超量回滚和重复确认保护。
本分支尚未增加云端整餐批量扣减事务接口，不得把多个独立消耗请求宣传成云端原子事务；正式联调前需补齐该接口及恢复机制。

## 测试与部署边界

新增纯计算和HTTP模拟测试，不使用用户CloudBase，不会输出真实密钥。
不修改 SQL、RPC、环境变量或现有库存；已有数据库不用重新初始化。
GitHub CI通过不代表真实云端新接口已经部署，也不代表微信/支付宝新版视觉已同步。

## English

Read-only recipe endpoints reuse CloudBase inventory RPC and test authentication. The embedded catalogue has 24 original basic templates. Freshness hints are request-scoped, not yet persisted in the cloud. Selection and recommendations never consume inventory; cloud cooking transactions and production auth remain out of scope for this patch.
