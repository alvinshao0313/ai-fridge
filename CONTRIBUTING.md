# 贡献指南（Contributing Guide）

欢迎参与 AI Fridge。项目以中文作为主要开发语言，同时保留英文术语、API 标识和英文文档入口，方便国际开发者参与。

## 1. 语言规范

- README、设计文档、开发说明：中文为主，英文摘要或术语为辅。
- 代码注释和 Docstring：优先使用中文，解释业务规则、边界条件和容易误解的实现。
- 变量名、函数名、类名、数据库字段、API 路径：使用清晰一致的英文。
- 用户可见文案：V0.1 默认简体中文；后续通过 i18n 增加英文。
- 错误码保持稳定；错误详情可以提供中文和英文版本。

## 2. 提交前要求

1. 较大的功能先创建 Issue 讨论。
2. 使用 Conventional Commits，例如：
   - `feat(inventory): 增加食材批次管理`
   - `fix(inventory): 修复重复扣减问题`
   - `docs: 补充中文部署说明`
   - `test(inventory): 增加批次隔离测试`
3. 库存变更必须有测试覆盖。
4. 不得提交密钥、真实购物小票、个人订单或其他隐私数据。
5. 食品储存建议必须注明来源、适用条件和更新时间。

## 3. 库存领域不变量

- 同种食材的不同购买批次不得自动合并。
- 一个批次可以拆分成多个库存单元。
- 数量和重量是独立计量维度。
- 库存变化必须记录事件；纠错通过冲正事件完成。
- 重试请求不得重复扣减库存。
- 新鲜度估计不能替代食品安全判断。

## 4. English

Contributions are welcome. Chinese is the primary language for comments and documentation. English identifiers are used for code, database fields, and API routes. Please add tests for inventory invariants and never commit secrets or personal shopping data.
