# 系统架构（Architecture）

## 1. 总体架构

V0.1 采用模块化单体（Modular Monolith），微信和支付宝小程序通过统一版本化 API 访问后端。生产数据库使用 PostgreSQL，本地测试允许使用 SQLite。

English: V0.1 uses a modular monolith. Mini-program clients call a versioned FastAPI API. PostgreSQL is the production database; SQLite is supported for local tests.

## 2. 核心领域

- **食材（Ingredient）**：标准食材词典及别名，不代表实际库存。
- **批次（Ingredient Batch）**：一次购买或入库形成的独立批次，同种食材不同批次不合并。
- **库存单元（Inventory Lot）**：批次在具体容器或储存位置中的物理分装。
- **库存事件（Inventory Event）**：购买、消耗、调整、移动、丢弃和冲正等库存变化记录。
- **储存位置（Storage Location）**：家庭自定义的冰箱、冷冻室、储藏柜等层级位置。
- **新鲜度（Freshness）**：对品质变化的估计，不是食品安全结论。
- **购物导入（Shopping Import）**：小票或订单识别的暂存记录，用户确认后才转成库存批次。

## 3. 库存一致性原则

1. 不同购买批次始终独立。
2. 数量与重量是两个独立计量维度。
3. 库存变更在事务中完成。
4. 事件记录用于审计，冲正不删除原事件。
5. 使用幂等键防止网络重试重复扣减。
6. 所有库存查询和写入未来都必须执行家庭成员授权校验。

## 4. 安全状态

用户认证和家庭授权尚未完成。当前版本仅适合本地开发和测试，不应直接用于公网生产环境。

## English

The domain model separates canonical ingredients, purchase batches, physical inventory lots, storage locations, and append-only inventory events. Freshness estimates must never be presented as food-safety guarantees.
